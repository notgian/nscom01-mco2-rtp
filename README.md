# Simple SIP Implementation for Audio and Voice Streaming

This is a simple bare-bones implementation with the very minimum requirements for a simple audio streaming application using SIP for intializing a connection, and RTP for transmitting the audio data.

## Run Instructions

Install the required dependencies.

```shell
pip install -r requirements.txt
```

Then run an instance of the application. You will probably need two of them.

```shell
python app.py
```

Follow the UI to first instantiate a client on both ends, then connect to the other accordingly.

### Streaming audio

In terms of audio files, the application ONLY supports streaming of .wav files in PCMU or PCMA format. As such other .wav formats will not be properly supported. The underlying audio library used to play the audio will still likely be able to play .wav files with other encodings, but it will not work as expected, especially with other sample rates higher than 8000 Hz. You may use the `convert.sh` script to convert an audio file to the required format.

```shell
./convert.sh audio_file.extension
# outputs as audio_file_g711.wav

```

## Application Features
- Client initialization with an arbitrary username
- Rudimentary client connection logic with SIP
- Automatic port selection for RTP and RTCP
- Full duplex communication
- Audio streaming from a .wav file and microphone

## Test cases and Examples
Outputs to these test cases can be seen in the `./samples` folder. They are labeled with the following convention: `example_{example number}{client: a | b}.txt`. Descriptions to each of these examples may be found below.

**Example 1: Simple Connection and Disconnection. No Audio Streaming.**
- A is initialized.
- B is initialized.
- A connects to B. Connection is established.
- A disconnects from B. Connection is terminated.
- Both applications are closed.

**Example 2: Connections with Incorrect Credentials and Disconnection From the Other End.**
- A is initialized.
- A attempts to connect to B with the wrong username (X). Nothing happens.
- B is initialized.
- A attempts to connect to B with the wrong username (X). Nothing happens.
- A connects to B with the correct username (B). Connection is established.
- B disconnects from A. Connection is terminated.
- Both applications are closed.

**Example 3: One-Way Audio Streaming.**
- A is initialized.
- B is initialized.
- A connects to B. Connection is established.
- A starts streaming audio to B
    - A periodically sends sender reports
    - B periodically sends receiver reports
- A stops sending the audio. RTCP reports are no longer sent.
- A disconnects from B. Connection is terminated.
- Both applications are closed.

**Example 4: Two-Way Audio Streaming and Abrupt Disconnection**
- A is initialized.
- B is initialized.
- A connects to B. Connection is established.
- A starts streaming audio to B
    - A periodically sends sender reports
    - B periodically sends receiver reports
- B starts streaming mic audio to A
    - B periodically sends sender reports
    - A periodically sends receiver reports
- A disconnects from B without either end stopping audio sending. Audio sending stops. RTCP reports are no longer sent. Connection is terminated.
- Both applications are closed.
