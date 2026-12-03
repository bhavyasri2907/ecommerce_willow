"""IDM-VTON running in-process on a CUDA GPU.

This mirrors the official inference code (IDM-VTON/gradio_demo/app.py,
`start_tryon`) step by step; the only changes are: models load once in
`load()`, the garment category is a parameter instead of hard-coded
"upper_body", and file paths are absolute instead of relative to the CWD.

Requirements:
  * NVIDIA GPU, ~16 GB+ VRAM (fp16), Linux or WSL2, Python 3.10
  * pip install -r requirements-gpu.txt (pins match IDM-VTON's environment.yaml)
  * IDM_VTON_REPO -> a clone of https://github.com/yisol/IDM-VTON whose ckpt/
    folder is populated from https://huggingface.co/spaces/yisol/IDM-VTON/tree/main/ckpt
    (densepose, humanparsing, openpose). The diffusion weights are pulled from
    the Hugging Face model repo IDM_VTON_WEIGHTS on first load.
"""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

from PIL import Image

from app.engines.base import (
    EngineCapabilities,
    EngineError,
    GarmentCategory,
    TryOnEngine,
    TryOnInput,
    TryOnOutput,
)

log = logging.getLogger(__name__)

WIDTH, HEIGHT = 768, 1024

# Human-parsing labels (IDM-VTON's utils_mask label_map) that must stay exactly as in the
# shopper's photo. Trying on a top never touches the bottoms, and vice versa.
_HEAD = (1, 2, 3, 11)  # hat, hair, sunglasses, head/face
_PROTECTED_LABELS = {
    GarmentCategory.UPPER_BODY: _HEAD + (5, 6, 9, 10, 12, 13),  # skirt, pants, shoes, legs
    GarmentCategory.LOWER_BODY: _HEAD + (4, 14, 15),  # upper clothes, arms
    GarmentCategory.DRESSES: _HEAD,
}
REQUIRED_CKPTS = (
    "ckpt/densepose/model_final_162be9.pkl",
    "ckpt/humanparsing/parsing_atr.onnx",
    "ckpt/humanparsing/parsing_lip.onnx",
    "ckpt/openpose/ckpts/body_pose_model.pth",
)


class LocalIDMVTONEngine(TryOnEngine):
    def __init__(self, repo: Path, weights: str, device: str, allow_experimental: bool):
        self.repo = Path(repo)
        self.weights = weights
        self.device = device
        self.allow_experimental = allow_experimental
        self._loaded = False
        self._load_lock = threading.Lock()
        # One GPU, one generation at a time.
        self._infer_lock = threading.Lock()

    # ------------------------------------------------------------------ info
    def capabilities(self) -> EngineCapabilities:
        # Bottoms come with a mask drawn from body keypoints (see services/body.py).
        experimental = (GarmentCategory.DRESSES,)
        return EngineCapabilities(
            name="local",
            model=f"IDM-VTON ({self.weights})",
            supported_categories=(GarmentCategory.UPPER_BODY, GarmentCategory.LOWER_BODY),
            experimental_categories=experimental if self.allow_experimental else (),
            output_resolution=(WIDTH, HEIGHT),
            runs_on=self.device,
            notes=(
                "Released checkpoint is trained on VITON-HD (upper-body garments).",
                "Lower-body/dress masks are supported by the code but quality is not "
                "guaranteed with this checkpoint.",
                "Licence: CC BY-NC-SA 4.0 (non-commercial).",
            ),
        )

    def is_ready(self) -> bool:
        return self._loaded

    # ------------------------------------------------------------------ load
    def _check_environment(self) -> None:
        if not (self.repo / "src" / "tryon_pipeline.py").exists():
            raise EngineError(
                f"IDM_VTON_REPO={self.repo} is not a clone of github.com/yisol/IDM-VTON"
            )
        missing = [
            p for p in REQUIRED_CKPTS
            if not (self.repo / p).exists() or (self.repo / p).stat().st_size < 1024
        ]
        if missing:
            raise EngineError(
                "Missing IDM-VTON checkpoints (download them from "
                "https://huggingface.co/spaces/yisol/IDM-VTON/tree/main/ckpt): "
                + ", ".join(missing)
            )
        import torch

        if self.device.startswith("cuda") and not torch.cuda.is_available():
            raise EngineError("LOCAL_DEVICE is CUDA but no CUDA GPU is available")

    def load(self) -> None:
        with self._load_lock:
            if self._loaded:
                return
            self._check_environment()
            for p in (self.repo, self.repo / "gradio_demo"):
                if str(p) not in sys.path:
                    sys.path.insert(0, str(p))

            import torch
            from diffusers import AutoencoderKL, DDPMScheduler
            from torchvision import transforms
            from transformers import (
                AutoTokenizer,
                CLIPImageProcessor,
                CLIPTextModel,
                CLIPTextModelWithProjection,
                CLIPVisionModelWithProjection,
            )

            import apply_net  # IDM-VTON/gradio_demo
            from preprocess.humanparsing.run_parsing import Parsing
            from preprocess.openpose.run_openpose import OpenPose
            from src.tryon_pipeline import StableDiffusionXLInpaintPipeline as TryonPipeline
            from src.unet_hacked_garmnet import UNet2DConditionModel as UNetGarment
            from src.unet_hacked_tryon import UNet2DConditionModel as UNetTryon
            from utils_mask import get_mask_location  # IDM-VTON/gradio_demo

            fp16 = torch.float16
            w = self.weights
            log.info("Loading IDM-VTON weights from %s (this takes a while)...", w)

            unet = UNetTryon.from_pretrained(w, subfolder="unet", torch_dtype=fp16)
            tokenizer_one = AutoTokenizer.from_pretrained(w, subfolder="tokenizer", use_fast=False)
            tokenizer_two = AutoTokenizer.from_pretrained(w, subfolder="tokenizer_2", use_fast=False)
            scheduler = DDPMScheduler.from_pretrained(w, subfolder="scheduler")
            text_encoder_one = CLIPTextModel.from_pretrained(w, subfolder="text_encoder", torch_dtype=fp16)
            text_encoder_two = CLIPTextModelWithProjection.from_pretrained(
                w, subfolder="text_encoder_2", torch_dtype=fp16
            )
            image_encoder = CLIPVisionModelWithProjection.from_pretrained(
                w, subfolder="image_encoder", torch_dtype=fp16
            )
            vae = AutoencoderKL.from_pretrained(w, subfolder="vae", torch_dtype=fp16)
            unet_encoder = UNetGarment.from_pretrained(w, subfolder="unet_encoder", torch_dtype=fp16)

            for m in (unet, unet_encoder, image_encoder, vae, text_encoder_one, text_encoder_two):
                m.requires_grad_(False)

            gpu_id = int(self.device.split(":")[1]) if ":" in self.device else 0
            self._parsing = Parsing(gpu_id)
            self._openpose = OpenPose(gpu_id)
            self._openpose.preprocessor.body_estimation.model.to(self.device)

            pipe = TryonPipeline.from_pretrained(
                w,
                unet=unet,
                vae=vae,
                feature_extractor=CLIPImageProcessor(),
                text_encoder=text_encoder_one,
                text_encoder_2=text_encoder_two,
                tokenizer=tokenizer_one,
                tokenizer_2=tokenizer_two,
                scheduler=scheduler,
                image_encoder=image_encoder,
                torch_dtype=fp16,
            )
            pipe.unet_encoder = unet_encoder
            pipe.to(self.device)
            pipe.unet_encoder.to(self.device)

            self._torch = torch
            self._pipe = pipe
            self._apply_net = apply_net
            self._get_mask_location = get_mask_location
            self._tensor_transform = transforms.Compose(
                [transforms.ToTensor(), transforms.Normalize([0.5], [0.5])]
            )
            self._to_tensor = transforms.ToTensor()
            self._densepose_cfg = str(self.repo / "configs" / "densepose_rcnn_R_50_FPN_s1x.yaml")
            self._densepose_ckpt = str(self.repo / "ckpt" / "densepose" / "model_final_162be9.pkl")
            self._loaded = True
            log.info("IDM-VTON loaded on %s", self.device)

    # ------------------------------------------------------------- inference
    def generate(self, request: TryOnInput) -> TryOnOutput:
        if not self._loaded:
            self.load()
        allowed = self.capabilities()
        if request.category not in allowed.supported_categories + allowed.experimental_categories:
            raise EngineError(f"Category {request.category.value} is not enabled on this engine")
        with self._infer_lock:
            try:
                return self._generate(request)
            except EngineError:
                raise
            except self._torch.cuda.OutOfMemoryError as exc:
                self._torch.cuda.empty_cache()
                raise EngineError("GPU out of memory", retryable=True) from exc

    def _generate(self, req: TryOnInput) -> TryOnOutput:
        import numpy as np
        from detectron2.data.detection_utils import _apply_exif_orientation, convert_PIL_to_numpy
        from torchvision.transforms.functional import to_pil_image

        torch, pipe, device = self._torch, self._pipe, self.device
        fp16 = torch.float16

        garm_img = req.garment.convert("RGB").resize((WIDTH, HEIGHT))
        human_img_orig = req.person.convert("RGB")

        if req.auto_crop:
            width, height = human_img_orig.size
            target_width = int(min(width, height * (3 / 4)))
            target_height = int(min(height, width * (4 / 3)))
            left = (width - target_width) / 2
            top = (height - target_height) / 2
            cropped = human_img_orig.crop((left, top, left + target_width, top + target_height))
            crop_size = cropped.size
            human_img = cropped.resize((WIDTH, HEIGHT))
        else:
            human_img = human_img_orig.resize((WIDTH, HEIGHT))

        # Automatic clothing mask: OpenPose keypoints + human parsing.
        small = human_img.resize((384, 512))
        keypoints = self._openpose(small)
        model_parse, _ = self._parsing(small)
        if req.mask is not None and not req.auto_crop:
            # Drawn down to the hem of a long top / frock: it covers the bottoms on purpose,
            # so only the head and hair are protected.
            mask = req.mask.convert("L").resize((WIDTH, HEIGHT))
            keep_mask = self._garment_area(mask, model_parse, None)
            mask = keep_mask
        else:
            mask, _ = self._get_mask_location("hd", req.category.value, model_parse, keypoints)
            mask = mask.resize((WIDTH, HEIGHT))
            keep_mask = self._garment_area(mask, model_parse, req.category)
        mask_gray = (1 - self._to_tensor(mask)) * self._tensor_transform(human_img)
        mask_gray = to_pil_image((mask_gray + 1.0) / 2.0)

        # DensePose body-surface map used as pose conditioning.
        human_arg = convert_PIL_to_numpy(_apply_exif_orientation(small), format="BGR")
        dp_device = "cuda" if device.startswith("cuda") else "cpu"
        args = self._apply_net.create_argument_parser().parse_args(
            ("show", self._densepose_cfg, self._densepose_ckpt, "dp_segm", "-v",
             "--opts", "MODEL.DEVICE", dp_device)
        )
        pose_img = args.func(args, human_arg)[:, :, ::-1]
        pose_img = Image.fromarray(np.ascontiguousarray(pose_img)).resize((WIDTH, HEIGHT))

        negative_prompt = "monochrome, lowres, bad anatomy, worst quality, low quality"
        with torch.no_grad(), torch.cuda.amp.autocast(), torch.inference_mode():
            (
                prompt_embeds,
                negative_prompt_embeds,
                pooled_prompt_embeds,
                negative_pooled_prompt_embeds,
            ) = pipe.encode_prompt(
                "model is wearing " + req.garment_description,
                num_images_per_prompt=1,
                do_classifier_free_guidance=True,
                negative_prompt=negative_prompt,
            )
            prompt_embeds_c, _, _, _ = pipe.encode_prompt(
                ["a photo of " + req.garment_description],
                num_images_per_prompt=1,
                do_classifier_free_guidance=False,
                negative_prompt=[negative_prompt],
            )
            pose_t = self._tensor_transform(pose_img).unsqueeze(0).to(device, fp16)
            garm_t = self._tensor_transform(garm_img).unsqueeze(0).to(device, fp16)
            generator = torch.Generator(device).manual_seed(req.seed)
            images = pipe(
                prompt_embeds=prompt_embeds.to(device, fp16),
                negative_prompt_embeds=negative_prompt_embeds.to(device, fp16),
                pooled_prompt_embeds=pooled_prompt_embeds.to(device, fp16),
                negative_pooled_prompt_embeds=negative_pooled_prompt_embeds.to(device, fp16),
                num_inference_steps=req.denoise_steps,
                generator=generator,
                strength=1.0,
                pose_img=pose_t,
                text_embeds_cloth=prompt_embeds_c.to(device, fp16),
                cloth=garm_t,
                mask_image=mask,
                image=human_img,
                height=HEIGHT,
                width=WIDTH,
                ip_adapter_image=garm_img,
                guidance_scale=2.0,
            )[0]

        out = images[0]
        area = keep_mask
        if req.auto_crop:
            out = out.resize(crop_size)
            human_img_orig.paste(out, (int(left), int(top)))
            out = human_img_orig
            full = Image.new("L", human_img_orig.size, 0)
            full.paste(keep_mask.resize(crop_size), (int(left), int(top)))
            area = full

        return TryOnOutput(
            image=out,
            mask_preview=mask_gray,
            metadata={"engine": "local", "device": device, "category": req.category.value},
            mask=area,
        )

    @staticmethod
    def _garment_area(mask: Image.Image, model_parse: Image.Image, category: GarmentCategory | None) -> Image.Image:
        """The inpainting mask minus the body parts that must not change
        (category None = only the head and hair)."""
        import numpy as np

        labels = np.array(model_parse.resize((WIDTH, HEIGHT), Image.NEAREST))
        protected = np.isin(labels, _PROTECTED_LABELS[category] if category else _HEAD)
        area = np.array(mask.convert("L")) >= 128
        return Image.fromarray(((area & ~protected) * 255).astype(np.uint8), mode="L")
