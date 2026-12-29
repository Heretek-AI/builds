# libosmos, ready to run

[libosmos](https://github.com/mrsirg97-rgb/libosmos) runs large AI models on an AMD Strix Halo machine (Ryzen AI Max) and serves them to apps that speak the OpenAI or Anthropic API. This download includes the parts of ROCm it needs, so you don't install ROCm or compile anything.

## Before you start

- A Strix Halo machine running Linux. No other graphics card works with this download.
- Python 3, and Hugging Face's download tool: `pipx install huggingface_hub`
- Permission to use the graphics card: `sudo usermod -aG render,video "$USER"`, then log out and in.
- For the large models, let the graphics card use more of your memory, then restart:

  ```sh
  echo 'options ttm pages_limit=29637704' | sudo tee /etc/modprobe.d/ttm.conf
  ```

## Run a model

Start with the smallest one, a 1.3 GB download:

```sh
./osmos osmos1.7b-q4 --serve
```

When it says it is listening, try it from another terminal, using the port it printed:

```sh
curl http://127.0.0.1:8091/v1/models
```

`./osmos --list` shows every model. `./osmos --doctor` checks your machine; ignore what it says about missing `git`, `make`, `gcc` or `hipcc`, which are only for compiling.

If a small model thinks for a long time and never answers, limit its thinking: add `"reasoning_budget_tokens": 300` to your request.

## Good to know

- Tested on a Ryzen AI Max+ 395 in an unprivileged Debian 13 container on Proxmox VE 9, with only `/dev/kfd` and `/dev/dri/renderD128` passed through. The 1.3 GB model wrote about 160 tokens per second. Larger models have not been tested yet.
- Models are saved in `~/Models/osmos`, outside this folder. To update, unpack the new download and delete the old folder.
- NPU support (`--npu`) is not included, because it needs AMD drivers installed on your system.
- `build.json` says exactly which source code and ROCm version this was made from.
