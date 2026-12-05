# Remote worker setup

The Actions workflows orchestrate a private Hugging Face Gradio Space worker.
The deployable worker template is included at spaces/free-worker/.

## Output settings

- Still images: 1280×720 PNG using SDXL Base, generated directly at 16:9.
- Video: native 1280×720 MP4 using Wan 2.1 T2V-14B Diffusers.
- Video length: approximately 1.06 seconds per job (17 frames at 16 fps).

The 14B Wan text-to-video model is selected because the Wan model matrix lists
it for native 720p output. Wan T2V 1.3B is listed for 480p, so it is no longer
the default. The 14B implementation uses Diffusers group offloading to reduce
GPU memory use.

## One-time configuration and deployment

1. Create a Hugging Face account and a token with write access to Spaces.
2. In repository Settings → Secrets and variables → Actions, add:
   - Variable HF_SPACE_ID, for example your-account/frameforge-free-worker.
   - Secret HF_TOKEN, containing the Hugging Face token. Do not paste it in chat.
3. In GitHub Actions, run Deploy free AI worker. It creates a private Space
   and requests ZeroGPU hardware.
4. Wait for the Space to finish building and downloading model weights.
5. Confirm both endpoints appear on the Space's View API page.

The same token is used by the deployment workflow to upload files and by the
generation workflow to authenticate API calls to the private Space. Keep it in
the GitHub secret store, not source code or workflow inputs.

## Triggering from ChatGPT

After this branch is reviewed and merged, a connected GitHub account can trigger
generation from chat by creating an issue with:
- Title beginning with [AI-GENERATE]
- Raw JSON body, e.g. {"kind":"image","prompt":"A cinematic underwater internet cable","seed":-1}

For video, set kind to video. Only repository owners, members and collaborators
can trigger generation through this issue route. The workflow posts a comment
containing the run link and seven-day artifact download URL.

## Free-tier limits and failure behavior

- Hugging Face documents 5 GPU-minutes/day for authenticated free accounts and
  2 minutes/day for unauthenticated users. Quota is shared across ZeroGPU Spaces.
- The video function has a 240-second GPU runtime ceiling, so one 720p video
  attempt could use most or all of the daily allowance.
- The image function has a 90-second GPU runtime ceiling.
- ZeroGPU uses a shared queue. Availability and waiting time are not guaranteed.
- A cold start, model download, quota exhaustion, timeout, dependency conflict
  or GPU memory error can fail a job.
- The workflow does not rotate identities, evade quotas, or retry endlessly.
- Artifacts expire after seven days. Do not commit model weights or generated
  binary assets to Git.
