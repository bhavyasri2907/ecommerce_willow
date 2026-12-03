# IDM-VTON — what it actually does (and doesn't)

Source: <https://github.com/yisol/IDM-VTON> · Paper: *Improving Diffusion Models for
Authentic Virtual Try-on in the Wild* (Choi et al., ECCV 2024) · Weights:
<https://huggingface.co/yisol/IDM-VTON>. Findings below were checked against the
repo's `gradio_demo/app.py` and the live Space API, not just the paper.

## Architecture

| Part | Role |
|---|---|
| **TryonNet** (SDXL-inpainting UNet, `src/unet_hacked_tryon.py`) | Inpaints the masked clothing region of the person photo |
| **GarmentNet** (SDXL UNet encoder, `src/unet_hacked_garmnet.py`) | Extracts low-level garment detail (texture, print, logos) and injects it via attention |
| **IP-Adapter** (CLIP ViT-H image encoder) | High-level garment semantics |
| Text prompts | `"model is wearing <desc>"` / `"a photo of <desc>"`, so a short garment caption helps |
| Preprocessing | OpenPose (keypoints) + human parsing (ATR/LIP ONNX) → clothing mask; DensePose → pose conditioning |

## Inputs and outputs

* Person photo: any size; resized to **768×1024** (3:4). Optional centre crop to 3:4.
* Garment photo: product-style shot (flat lay / ghost mannequin works best).
* Garment description, denoising steps (default 30), seed (deterministic).
* Output: 768×1024 image, plus the masked person image.

## Real-world limits

* **Garment categories:** the released checkpoint is trained on **VITON-HD = upper-body only**.
  `utils_mask.get_mask_location` *can* build `lower_body` / `dresses` masks (from the
  DressCode code path), but no DressCode checkpoint is public, so quality for bottoms and dresses
  is unreliable. The public Space hard-codes `upper_body`. Shoes, bags and accessories are out of scope.
  → In Willow: `TOP` is supported, `PANTS` is experimental on the local engine only (off by default),
  and the rest are rejected with HTTP 422.
* **Photos:** best with a front-facing, single person, upper body clearly visible, plain background.
  Heavy occlusion (crossed arms, bags), side poses and multiple people degrade results.
* **Fit/size:** IDM-VTON shows *appearance*, not size. It does not know the user's measurements
  or the garment's size chart. That's what the future 3D avatar feature is for.
* **Hardware:** fp16 inference needs roughly **16–24 GB VRAM** (A10G/L4/RTX 4090/A100); ~10–20 s per
  image on an A100 at 30 steps. CPU inference is impractical. This dev laptop (Intel Iris Xe) cannot run it.
* **Licence: CC BY-NC-SA 4.0.** Non-commercial only. A commercial Willow launch needs either a
  licence from the authors or a commercially licensed model swapped in behind the same engine interface.

## Engines in this service

| Engine | Where it runs | Use for |
|---|---|---|
| `hf_space` | Official Space `yisol/IDM-VTON` on Hugging Face ZeroGPU | Development on machines without a GPU. Photos leave your machine; shared queue/quota |
| `local` | In-process on your own CUDA GPU (cloud VM or server) | Staging/production. Photos stay on your infrastructure |

Both return the same real model output; only where the GPU lives differs.
