# Shared Lambda container image for asynchronous workers only.
# ARM64/Graviton2 base for 20% cost saving. The interactive API uses the
# dedicated minimal image in lambda-api.Dockerfile.
# CMD is overridden per function in Terraform (image_config.command).

FROM public.ecr.aws/lambda/python:3.11-arm64

# Install build dependencies for C extensions (cryptography, bcrypt, lxml)
RUN yum install -y gcc python3-devel libxml2-devel libxslt-devel && yum clean all

# Install uv for fast dependency installation
RUN pip install --no-cache-dir uv

# Set working directory to Lambda task root
WORKDIR ${LAMBDA_TASK_ROOT}

# Copy dependency manifest and its lockfile
COPY pyproject.toml uv.lock ./

# Install base runtime dependencies plus worker-only extraction dependencies,
# at the versions pinned in uv.lock rather than whatever the pyproject ranges
# resolve to on build day (see the comment in lambda-api.Dockerfile: an
# unpinned fastapi took dev down). --no-emit-project keeps the project itself
# out of the resolution; its source tree is copied below.
RUN uv export --frozen --no-dev --extra worker --extra transcode --no-emit-project \
      --format requirements-txt -o /tmp/requirements.txt \
    && uv pip install --system --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

# ffmpeg for the listening copies of the Deepgram worker (task-641): an Ogg/Opus,
# WebM or AMR audio gets an AAC copy iOS can play. The `transcode` extra above
# only carries the binary -- a static aarch64 build, so the glibc 2.26 of this
# base does not constrain it (checked on the locked wheel: "ELF 64-bit LSB
# executable, ARM aarch64, statically linked", 51 MB). Linked onto the PATH,
# where the worker looks for it, then qualified on this very image: the build
# fails if the binary does not run here or lacks a decoder, a demuxer or the
# encoder the copies need, rather than the worker finding out per voice note.
RUN ln -s "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg \
    && python -c "import subprocess; \
run = lambda *a: subprocess.run(['ffmpeg', '-hide_banner', *a], check=True, capture_output=True, text=True).stdout; \
lines = lambda out: {l.split()[1] for l in out.splitlines() if len(l.split()) > 1}; \
missing = {'opus', 'vorbis', 'amrnb', 'amrwb'} - lines(run('-decoders')); \
missing |= {'aac'} - lines(run('-encoders')); \
missing |= {'ogg', 'matroska,webm', 'amr', 'mp4'} - lines(run('-demuxers')) - lines(run('-muxers')); \
assert not missing, f'ffmpeg lacks {sorted(missing)}'; \
print(run('-version').splitlines()[0])"

# Copy application code
COPY media_summarizer/ ./media_summarizer/

# Lambda runs as a non-root user. Restrictive umask on the host (e.g. 0600 files)
# propagates through COPY, so the runtime user can't read the files. Fix by
# making everything world-readable (and dirs world-executable) inside the image.
RUN chmod -R a+rX ${LAMBDA_TASK_ROOT}

# Default to one valid worker handler; Terraform overrides this for every
# deployed worker with the mapping in lambda_workers.tf.
CMD ["media_summarizer.workers.lambda_handlers.article_extraction_handler"]
