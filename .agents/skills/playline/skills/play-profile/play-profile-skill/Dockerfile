FROM harbor.xkdevops.net/library/xcflow/python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XC_FLOW_HOST=0.0.0.0 \
    XC_FLOW_ROLE=web \
    PLAYLINE_HOST=1

WORKDIR /workspace
EXPOSE 8765
CMD ["python3", "-u", "skills/play-profile/play-profile-skill/scripts/serve_flow.py", "--port", "8765", "--no-open"]
