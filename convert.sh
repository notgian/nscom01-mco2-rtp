#!/bin/bash
# FFMPEG options provided by gemini

# Check if an input file was provided
if [ -z "$1" ]; then
    echo "Usage: ./convert.sh <input_audio_file>"
    exit 1
fi

INPUT_FILE="$1"
OUTPUT_FILE="${INPUT_FILE%.*}_g711.wav"

echo "Converting file to G.711 u-law, 8000Hz, Mono Channel"

ffmpeg -y -i "$INPUT_FILE" \
       -ar 8000 \
       -ac 1 \
       -codec:a pcm_mulaw \
       "$OUTPUT_FILE"
