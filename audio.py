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


class MicRecorder:
    def __init__(self, sample_rate=8000):
        self.sample_rate = sample_rate
        self.chunk_size = int(SAMPLE_LENGTH_SEC * sample_rate)  # 20ms at 8000Hz
        
        self.is_recording = False
        self._pyaudio = pyaudio.PyAudio()

        info = self._pyaudio.get_default_input_device_info()
        
        # Open stream for INPUT
        self.stream = self._pyaudio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=self.sample_rate,
            input=True,         # We are taking audio IN
            output=True,       # Not playing it back
            frames_per_buffer=self.chunk_size,
            input_device_index=info['index'], 
        )
        
        # This will hold the function that sends the RTP packet
        self.on_data_callback = None

    def _record_loop(self):
        while self.is_recording:
            try:
                if not self.stream.is_active() or self.stream.is_stopped():
                    time.sleep(0.001)
                    continue
                avail_frames = self.stream.get_read_available()
                if avail_frames < self.chunk_size:
                    time.sleep(0.001)
                    continue
                # Read raw PCM data from the microphone
                raw_data = self.stream.read(self.chunk_size, exception_on_overflow=False)
                
                # If we have a callback set, send the data to it
                if self.on_data_callback:
                    self.on_data_callback(raw_data)
            except OSError as e:
                # Error -9981 (Input overflowed) or -9980 (Output underflowed)
                # are common here. Just log and clear the buffers.
                print(f"ALSA Sync Issue: {e}")
                # self.stream.stop_stream()
                time.sleep(0.5) # Let the hardware settle
            except Exception as e:
                print(f"Mic capture error: {e}")
                self.is_recording = False

    def start(self, callback):
        """Pass the method that handles sending RTP packets as the callback"""
        self.on_data_callback = callback
        self.is_recording = True
        self.stream.start_stream()
        Thread(target=self._record_loop, daemon=True).start()

    def stop(self):
        self.is_recording = False
        if self.stream.is_active():
            self.stream.stop_stream()

    def close(self):
        self.stop()
        self.stream.close()
        self._pyaudio.terminate()

        
def main():
    # not included in the commit, pls use ur own file
    # filename = "tox_g711.wav" 
    #
    # try:
    #     data, samplerate = sf.read(filename, dtype='int16')
    #
    #     player = AudioPlayer(sample_rate=samplerate)
    #     player.start()
    #
    #     print(f"Playing {filename} ({samplerate}Hz)...")
    #
    #     chunk_size = int(samplerate * SAMPLE_LENGTH_SEC) # 20ms: 8000 * 0.02
    #     for i in range(0, len(data), chunk_size):
    #         chunk = data[i:i + chunk_size].tobytes()
    #         player.push_rtp_payload(chunk)
    #         time.sleep(0.018)
    #
    #     while not player.audio_queue.empty():
    #         time.sleep(0.1)
    #
    # except Exception as e:
    #     print(f"An error occurred: {e}")
    # finally:
    #     player.stop()

    samplerate = 8000

    player = AudioPlayer(sample_rate=samplerate)
    player.start()
    #
    #     for i in range(0, len(data), chunk_size):
    #         chunk = data[i:i + chunk_size].tobytes()
    #         player.push_rtp_payload(chunk)
    #         time.sleep(0.018)
    #
    #     while not player.audio_queue.empty():
    #         time.sleep(0.1)
    #
    # except Exception as e:
    #     print(f"An error occurred: {e}")
    # finally:
    #     player.stop()

    rec = MicRecorder(samplerate)
    rec.start(player.push_rtp_payload)

    while True: pass


if __name__ == "__main__":
    main()
