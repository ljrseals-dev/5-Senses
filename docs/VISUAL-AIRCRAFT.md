# Optional aircraft image pipeline

**Status:** Experimental optional subsystem. It does not change the classical
Brain, Archive, Memory, Expert, or existing Eyes/Ears behavior.

## Scope

The module at body_of_secrets/visual/aircraft provides prompt construction,
local FLUX inference, local AircraftFLUX LoRA loading, explicit image
dimensions and seeds, optional optical/sensor perturbations, and SHA-256
artifact manifests. It does not download checkpoints, resolve model
identifiers from the Hub, or fall back to remote inference.

## Install

Install the base project as usual, then install the optional visual stack:

    pip install -e '.[visual]'

PyTorch installation varies by CUDA, ROCm, MPS, and CPU platform. If the
default package index does not provide the correct build for the target
machine, install the appropriate PyTorch build first, then install the
remaining visual extra without replacing that build.

## Provision model artifacts

Obtain FLUX.1-schnell and AircraftFLUX-LoRA separately, review their model
cards and licenses, and place complete artifacts in local directories. The
pipeline accepts filesystem directories, not Hub IDs. The FLUX directory must
contain a Diffusers pipeline layout and safetensors weights; pickle-capable
checkpoint suffixes such as .bin, .pt, and .ckpt are rejected. The LoRA
directory must contain exactly one safetensors weight file supported by the
installed Diffusers version.

No weights are committed. The output sidecar records SHA-256 manifests of the
actual local model and LoRA files.

## Generate

    from body_of_secrets.visual.aircraft import (
        build_aircraft_prompt,
        run_aircraft_pipeline,
    )

    prompt = build_aircraft_prompt(
        "commercial airliner",
        "low Earth orbit above the sunlit atmospheric horizon",
        lighting="hard sunlight with blue atmospheric scattering",
        camera="85mm aviation photography lens",
        details="fine panel lines, rivets, realistic orbital reflections",
    )

    result = run_aircraft_pipeline(
        prompt=prompt,
        model_dir="/models/FLUX.1-schnell",
        lora_dir="/models/AircraftFLUX-LoRA",
        output_path="output/aircraft.png",
        width=1024,
        height=1024,
        steps=4,
        seed=42,
    )

    print(result)

The raw image is saved beside the final image as aircraft.raw.png. The final
image is aircraft.png; provenance is written to
aircraft.png.metadata.json. Prompting for 8K does not create an 8K image.
Dimensions are explicit and capped at 4,194,304 pixels.

## Sensor perturbations

The third-party source is not vendored. Clone and inspect it separately:

    git clone https://github.com/adampjan/sim-to-real-sensor-perturbation.git

Pass the checkout root and explicitly opt into effects:

    result = run_aircraft_pipeline(
        prompt=prompt,
        model_dir="/models/FLUX.1-schnell",
        lora_dir="/models/AircraftFLUX-LoRA",
        output_path="output/aircraft.png",
        perturbation_root="/opt/sim-to-real-sensor-perturbation",
        apply_lens=True,
        apply_sensor_noise=True,
        seed=42,
    )

The adapter follows the upstream README and inspected source revision
285f42f025e6e25a5c8980d5e3ff46afce67bee6. The upstream README labels PTLens
distortion, polynomial-angular vignetting, poly3 chromatic aberration,
Poisson-Gaussian noise, and exposure adjustment as validated in its associated
study; other listed effects are experimental. This adapter uses validated
lens and noise methods only.

The upstream lens map generator uses a Python pixel loop. The default map
resolution is deliberately conservative (256); increasing it can
substantially increase processing time. Map resolution is independent of
output image resolution.

The source checkout's actual commit is not automatically attested. Verify it
independently before relying on the recorded inspected revision. Review and
retain the upstream license notice when using that code.

## Reproducibility and limitations

- Model and LoRA directories must already exist locally.
- Diffusers receives local_files_only=True for base model loading; LoRA
  loading is passed a validated local directory, never a Hub identifier.
- Model and LoRA contents are SHA-256 hashed into the sidecar. Hashing large
  checkpoints can take time.
- A seed is supplied to the Diffusers generator. Bit-identical output across
  different GPU models, drivers, library versions, and kernels is not
  guaranteed.
- Sensor noise uses a fixed seed and restores NumPy's prior global RNG state.
- Requested sensor effects fail closed if the local source checkout is absent.
- This pipeline is not evidence that a generated aircraft is physically
  accurate or a real photograph.

## Tests

Unit tests cover dimensions, prompt construction, local artifact hashing, and
fail-closed sensor configuration. They do not download model weights or claim
real FLUX inference, CUDA performance, or third-party numerical parity.
