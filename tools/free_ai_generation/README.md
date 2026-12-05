# Remote worker setup

The Actions workflows orchestrate a private Hugging Face Gradio Space worker.
The deployable worker template is included at spaces/free-worker/.

## Worker API

- /generate_image(prompt: str, seed: int) returns a PNG file.
- /generate_video(prompt: str, seed: int) returns an MP4 file.

The included worker uses SD-Turbo for 512×512 stills and Wan2.1 T2V-1.3B for
very short 480p video clips. It is an experimental, low-quota configuration,
not a bulk-production system. Review each model's license before publication
or monetized use.

## One-time configuration and deployment

1. Create a Hugging Face account and a token with write access to Spaces.
2. In repository Settings → Secrets and variables → Actions, add:
   - Variable HF_SPACE_ID, for example your-account/frameforge-free-worker.
   - Secret HF_TOKEN, containing the Hugging Face token. Do not paste it in chat.
3. In GitHub Actions, run Deploy free AI worker.
4. In the created private Space's Settings → Hardware, select ZeroGPU.
5. Wait for the Space to finish building and downloading model weights.
6. Confirm both endpoints appear on the Space's View API page.

The same token is used by the deployment workflow to upload files and by the
generation workflow to authenticate API calls to the private Space. Keep it in
the GitHub secret store, not source code or workflow inputs.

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
repository's default branch, the Space has been deployed, ZeroGPU has been
selected, and the Actions variable and secret are configured.

## Free-tier limits and failure behavior

- Hugging Face currently documents 5 GPU-minutes/day for authenticated free
  accounts and 2 GPU-minutes/day for unauthenticated users. Quota is shared
  across Spaces and resets 24 hours after first GPU use.
- ZeroGPU uses a shared queue. Availability and waiting time are not guaranteed.
- A cold start, model download, quota exhaustion, timeout, dependency conflict
  or GPU memory error can fail a job.
- The workflow does not rotate identities, evade quotas, or retry endlessly.
- Artifacts expire after seven days. Do not commit model weights or generated
  binary assets to Git.
