#!/usr/bin/env bash
# simple fake claude CLI for testing
# reads prompt from stdin or argument and outputs a JSON blob
PROMPT=""
if [ -t 0 ]; then
    # stdin not piped, maybe argument provided
    PROMPT="$*"
else
    read -r PROMPT
fi
# produce JSON mimicking claude output
cat <<EOF
{"result":"ECHO: $PROMPT","stop_reason":"stop_sequence","usage":{"input_tokens":${#PROMPT},"output_tokens":1}}
EOF
