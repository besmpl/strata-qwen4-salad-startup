# Strata Qwen4 durable-start bundle — experimental

This bundle re-downloads and checks both pinned SC117 UD-Q4_K_XL shards on a fresh instance, then asks the Strata image to import them as local files. It contains no credentials or model weights. **This path has not yet been validated end-to-end on Salad, and no second container has been deployed.** The current instance is separate and unchanged.

The script requires the official `ghcr.io/niko1221/strata:0.2.28-cuda12` image (verify tag and GPU driver compatibility), 250 GB ephemeral disk, 38 GB RAM, 24 GB GPU, port 8080, and a stable `API_KEY` secret of at least 16 characters injected securely as an environment variable. Configure Salad gateway authentication too. `API_KEY` is a separate model bearer key; do not put Salad's control-plane key here. The config starts 32K context, one request, int8 KV, with vision and drafting off. Actual model ID must be checked via `/v1/models` after startup; it may differ from the existing server.

Each allocation downloads ~36.2 GB and performs model preparation, which can take a long time. A reboot or reallocation loses downloaded files on ephemeral disk and triggers a new download; there is no guarantee of uninterrupted availability. Configure readiness checks with a sufficiently long startup grace period. Disk reuse speeds restarts only when the platform retains it.

Run `python3 start.py` as the container command in the official image after supplying `API_KEY`. Do not deploy from mutable, unauthenticated script URLs: pin the source to a Git commit and verify its SHA-256. Do not store keys in this repository or logs. Keep independent moderation/access controls for an abliterated model.

## Verification status

The shard hashes are from the pinned Hugging Face model revision. Local tests exercise download, hash mismatch and secret validation, but do not validate the Strata engine, image compatibility, download capacity, external gateway, restart or live model inference. This is a candidate, not a proven durable production deployment.
