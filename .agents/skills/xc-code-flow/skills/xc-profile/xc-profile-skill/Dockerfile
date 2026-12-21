FROM harbor.xkdevops.net/library/xcflow/python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XC_FLOW_HOST=0.0.0.0 \
    XC_FLOW_ROLE=web \
    OPENCODE_DB=/host-opencode/opencode.db

WORKDIR /workspace
EXPOSE 8765
CMD ["python3", "-u", ".opencode/skills/xc-profile-skill/scripts/serve_flow.py", "--port", "8765", "--no-open"]
