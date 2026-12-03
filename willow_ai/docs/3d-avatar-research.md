# Personalised 3D avatar: technology options (research, not implemented)

Goal: the user enters height, weight, body measurements and skin tone, gets a 3D avatar,
and can view Willow outfits on it. This complements IDM-VTON: 2D try-on shows
*appearance*; a measured avatar can show *fit and size*.

> Licences change. Verify each one before adopting it, especially for commercial use.

## 1. Parametric body model (measurements → mesh)

| Option | Notes | Licence (verify) |
|---|---|---|
| **SMPL / SMPL-X** (MPI) | Industry-standard parametric body; ~10 shape params (betas) + pose; huge research ecosystem | Research-only; commercial via Meshcapade |
| **STAR** | SMPL successor, fewer artefacts | Research-only |
| **Anny** (NAVER LABS, 2025) | Parametric human driven by interpretable phenotype params (age, height, weight, proportions) | Reported as permissive (Apache 2.0) |
| **MakeHuman / MPFB (Blender)** | Slider-based human generator, mature, exports rigged glTF | Generated assets CC0; tool AGPL |

**Measurements → shape:** fit the body-model parameters to the user's inputs (height, weight,
chest, waist, hips, inseam) by optimisation, measuring the mesh along fixed landmark paths
(see open-source "SMPL-Anthropometry"-style tools), or train a small regressor
(measurements → betas) on synthetic bodies. Python/PyTorch fits naturally into `willow_ai`
as a new `/api/v1/avatar` router.

**Skin tone:** albedo texture plus a tint parameter (e.g. Monk Skin Tone scale swatches) applied in
the material; no ML needed.

## 2. Garments on the avatar

| Approach | Realism | Effort per product |
|---|---|---|
| **Template garments per category** (rigged glTF tops/bottoms, recoloured/textured from product data) | Medium | Low; good first step |
| **Pro 3D garments** (CLO3D / Marvelous Designer exports from sellers' patterns) | High, size-accurate | High; needs seller pattern data |
| **Learned draping** (TailorNet, DrapeNet, HOOD) on SMPL bodies | High, fast inference | Research code; SMPL-bound licences |
| **Physics cloth sim** (Blender cloth, offline in a worker) | High | Slow, GPU/CPU heavy |
| **Image → 3D garment** (e.g. Garment3DGen-style research) | Emerging | Not production-ready yet |

## 3. Rendering in Willow's React frontend

* **three.js + React Three Fiber + drei**: load glTF/GLB avatars, orbit controls, PBR lighting.
  Fits the existing React stack.
* Format: **glTF 2.0 / GLB** (with Draco/meshopt compression) served by Spring Boot or object storage.
* Optional: Babylon.js (alternative), `<model-viewer>` for simple viewing / AR Quick Look.

## 4. Data and integration

* Store body profile (measurements, skin tone, units) in PostgreSQL via Spring Boot. It's personal
  data, so it needs explicit consent and deletion support.
* `willow_ai` generates/fits the avatar mesh (`POST /api/v1/avatar`), returns a GLB URL.
* Size recommendation can reuse the same measurements against product size charts, an
  early, high-value feature even before full 3D draping.

## Suggested phasing

1. Body-profile form + size recommendation (no 3D yet).
2. Measured avatar (Anny or MakeHuman for licence-friendliness) rendered with React Three Fiber.
3. Template garments per category, textured from Willow product images.
4. Learned/physics draping for size-accurate fit.
