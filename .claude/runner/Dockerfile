# The image of the runner with RUNNER_ISOLATION=docker: the agent and the checks run
# in it. Add the packages of the project here; files for COPY lie next to this file.
# The runner tags the image by the content of this directory and rebuilds it with
# --pull --no-cache when it is older than 7 days, so claude stays current.
FROM debian:13-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
    bash ca-certificates curl git procps python3 \
 && rm -rf /var/lib/apt/lists/*
# The installer puts claude under /root, which the user of the container cannot read,
# so the file itself is copied out.
RUN curl -fsSL https://claude.ai/install.sh | bash \
 && cp -L /root/.local/bin/claude /usr/local/bin/claude \
 && chmod 755 /usr/local/bin/claude \
 && rm -rf /root/.local /root/.claude /root/.claude.json
ENV LANG=C.UTF-8 DISABLE_AUTOUPDATER=1
