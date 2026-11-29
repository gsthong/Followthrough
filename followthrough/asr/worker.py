"""One bounded CPU inference process. stdout contains transcript JSON only."""

import json
import resource
import sys

resource.setrlimit(resource.RLIMIT_CPU, (70, 70))
resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))


def main():
    import av
    import numpy as np
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    path, model_name, cache, language = sys.argv[1:]
    if model_name not in {"tiny", "base", "small"}:
        return 20
    try:
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            num_workers=1,
            download_root=cache,
            local_files_only=True,
        )
    except Exception:
        return 20
    try:
        with av.open(path) as container:
            stream = next((stream for stream in container.streams if stream.type == "audio"), None)
            if stream is None:
                return 22
            duration = (
                float(stream.duration * stream.time_base)
                if stream.duration is not None
                else float(container.duration / av.time_base)
                if container.duration is not None
                else None
            )
            if duration is None or duration > 120:
                return 21
        audio = decode_audio(path, sampling_rate=16000)
        if len(audio) > 120 * 16000:
            return 21
        if not len(audio) or not np.isfinite(audio).all():
            return 22
        segments, info = model.transcribe(
            audio,
            language=language or None,
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        if not text or len(text) > 20000:
            return 22
        print(json.dumps({"text": text, "language": info.language}, ensure_ascii=False))
        return 0
    except Exception:
        return 22


if __name__ == "__main__":
    raise SystemExit(main())
