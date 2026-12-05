# Remote worker setup

The Actions workflow orchestrates a Hugging Face Gradio Space worker. The worker
template is included at spaces/free-worker/.

## Worker API

- /generate_image(prompt: str, seed: int) returns a PNG file.
- /generate_video(prompt: str, seed: int) returns an MP4 file.

The included worker uses SD-Turbo for 512×512 stills and Wan2.1 T2V-1.3B for
very short 480p video clips. It is an experimental, low-quota configuration,
not a bulk-production system. Review each model's license before publication
or monetized use.

## GitHub configuration

Set repository Actions variable:

| Name | Required | Example |
|---|---:|---|
| HF_SPACE_ID | Yes | your-account/frameforge-free-worker |
| HF_IMAGE_API_NAME | No | /generate_image |
| HF_VIDEO_API_NAME | No | /generate_video |

Set HF_TOKEN as a repository Actions secret. A token is needed to consume the
authenticated free-account ZeroGPU allowance (currently 5 GPU minutes/day).
Without a token, requests use the unauthenticated allowance (currently 2
GPU minutes/day). Never put tokens in source files, prompts, workflow inputs
or chat messages.

## Triggering from ChatGPT

After this branch is reviewed and merged, a connected GitHub account can trigger
generation from chat by creating an issue with:

- Title beginning with [AI-GENERATE]
- Raw JSON body, for example:

    {"kind":"image","prompt":"A cinematic underwater internet cable on the ocean floor, documentary lighting","seed":-1}

For video, set kind to video. Only repository owners, members and collaborators
can trigger generation through this issue route. The workflow posts a comment
containing the run link and seven-day artifact download URL. The original manual
Actions form remains available as a fallback.

This chat trigger is not active until the pull request is merged into the
repository's default branch, the Space is deployed, and the Actions variable
and secret are configured.

## Deployment checklist

1. Create a Hugging Face Gradio Space and select ZeroGPU hardware.
2. Upload the three files from spaces/free-worker/ to the Space repository.
3. Wait for the Space to build and download the model weights.
4. Check that both endpoints appear on the Space's View API page.
5. Add the Actions variable and secret listed above.
6. Merge the Frameforge pull request to enable the issue-based chat trigger.
7. Request one small image generation first. Check the Action log and artifact
   before trying the video endpoint.

## Limits and failure behavior

- Hugging Face currently documents 5 GPU-minutes/day for authenticated free
  accounts and 2 GPU-minutes/day for unauthenticated users. Quota is shared
  across Spaces and resets 24 hours after first GPU use.
- ZeroGPU uses a shared queue. Availability and waiting time are not guaranteed.
- A cold start, model download, quota exhaustion, timeout, dependency conflict
  or GPU memory error can fail a job.
- The workflow does not rotate identities, evade quotas, or retry endlessly.
- Artifacts expire after seven days. Do not commit model weights or generated
  binary assets to Git.
