import pyaudio
import queue
import time
import soundfile as sf
from threading import Thread


SAMPLE_LENGTH_MS = 20
SAMPLE_LENGTH_SEC = SAMPLE_LENGTH_MS/1000


class AudioPlayer:
    """ Dead simple class to play audio and manage a simple audio stream """
    def __init__(self, codec='PCMU', sample_rate=8000):
        if codec not in ['PCMU', 'PCMA']:
            raise ValueError('Invalid codec specified. Only PCMU and PCMA are supported')

        self.chunk_size = int(SAMPLE_LENGTH_SEC * sample_rate)  # 20ms at 8000Hz
        self.sample_rate = sample_rate
        self.codec = codec
        self.audio_queue = queue.Queue()

        self.is_playing = False
        self._pyaudio = pyaudio.PyAudio()

        self.stream = self._pyaudio.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.sample_rate,
                output=True,
                input=False,
                frames_per_buffer=self.chunk_size,
        )

    def push_rtp_payload(self, payload):
        self.audio_queue.put(payload)

    def _play_loop(self):
        while self.is_playing:
            try:
                data = self.audio_queue.get(timeout=1)

                self.stream.write(data)
            except queue.Empty:
                pass
            except Exception as e:
                print(f'thread died or smth {e}')

    def start(self):
        self.stream.start_stream()
        
        # play the audio
        self.is_playing = True
        Thread(target=self._play_loop, daemon=True).start()

    def stop(self):
        self.is_playing = False
        self.stream.stop_stream()

    def close(self):
        self.stream.close()
        self._pyaudio.terminate()

        
def main():
    # not included in the commit, pls use ur own file
    filename = "tox_g711.wav" 

    try:
        data, samplerate = sf.read(filename, dtype='int16')
        
        player = AudioPlayer(sample_rate=samplerate)
        player.start()

        print(f"Playing {filename} ({samplerate}Hz)...")

        chunk_size = int(samplerate * SAMPLE_LENGTH_SEC) # 20ms: 8000 * 0.02
        for i in range(0, len(data), chunk_size):
            chunk = data[i:i + chunk_size].tobytes()
            player.push_rtp_payload(chunk)
            time.sleep(0.018)

        while not player.audio_queue.empty():
            time.sleep(0.1)
            
    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        player.stop()


if __name__ == "__main__":
    main()
