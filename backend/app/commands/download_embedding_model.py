from app.services.embeddings import CACHE, MODEL, REV, MiniLM


def main():
    import os

    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "180")
    from huggingface_hub import snapshot_download

    snapshot_download(
        MODEL,
        revision=REV,
        local_dir=CACHE,
        allow_patterns=["*.json", "vocab.txt", "model.safetensors"],
        max_workers=3,
    )
    model = MiniLM()
    print(model.info, model.query("Library opening hours").shape)


if __name__ == "__main__":
    main()
