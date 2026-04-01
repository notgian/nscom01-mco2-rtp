from sip import SdpPacket as sdp
from sip import SdpPacket as sdp
from sip import SipPacket as sip
from sip import SessionHandler
from audio import AudioPlayer, SAMPLE_LENGTH_SEC
from threading import Thread
from rtp import RtpPacket

import signal
import curses
import time
import socket
import logging
import sys
import random
import numpy as np
import soundfile as sf
import tkinter as tk

class Client:
    def __init__(self, myip, sip_port, username='Annonymous', logger=None):
        self.session = SessionHandler(src_ip=myip,
                                      src_port=sip_port,
                                      username=username,
                                      on_connect_cb=self._on_connect,
                                      on_disconnect_cb=self._on_disconnect)
        self.player = None

        self.rtp_sock = None

        # rtp variables
        self.rtp_ssrc = None
        self.rtp_seq_num = None
        self.rtp_timestamp = None

        # rtcp sender exclusive data
        # self.rtcp_packet_count = None
        # self.rtcp_octet_count = None

        # rtcp report block data
        # self.remote_ssrc = None
        # self.expected_prior = 0    # for loss calc
        # self.received_prior = 0
        # self.rtcp_max_seq = 0
        # self.rtcp_transit = 0
        # self.rtcp_jitter = 0
        # self.rtcp_lsr = 0
        # self.rtcp_dlsr = 0
        
        # sender options and stats
        self.sender_info = {
            "seq": 0,
            "timestamp": 0,
            "ssrc": None
        }

        self.receiver_info = {
            "seq": 0,
            "timestamp": 0,
            "ssrc": None
        }

        self.logger = logger or logging.getLogger(f'client | {username}@{myip}')

        if not self.logger.handlers:
            self.logger.setLevel(logging.DEBUG)
            handler = logging.StreamHandler(sys.stdout)
            handler.setLevel(logging.DEBUG)

            handler.setFormatter(logging.Formatter(
                f'[%(asctime)s] [%(levelname)s] [<{username}@{myip}>] %(message)s',
                datefmt='%H:%M:%S'
            ))

            self.logger.addHandler(handler)

        signal.signal(signal.SIGINT, self.close)

        # init the audio player here
        self.player = AudioPlayer(sample_rate=8000)

        # other options
        self._buffsize = 2048
        self._timeout = 0.5

        self.logger.debug('Client Initialized')

    def _on_connect(self):
        """ On connect, we create an RTP socket based on the options of the session handler """
        self.log(f"{self.session.local_rtp_ip}:{self.session.local_rtp_port}")

        local_rtp_ip = self.session.local_rtp_ip
        local_rtp_port = self.session.local_rtp_port

        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        
        self.log("Creating RTP socket...")
        try: 
            self.rtp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.rtp_sock.settimeout(self._timeout)
            self.rtp_sock.bind((local_rtp_ip, local_rtp_port)) 
        except socket.error as e:
            self.log(f"Failed to create or bind socket: {e}")
            self.rtp_sock = None

        self.log("Initializing audio player...")
        self.player = AudioPlayer(sample_rate=8000)
        self.player.start()

        self.log(f"Listening on RTP socket @ {local_rtp_ip}:{local_rtp_port}")

        Thread(target=self._rtp_listen, args=[remote_rtp_ip, remote_rtp_port], daemon=True).start()

    def _on_disconnect(self):
        """ On connect, we create an RTP socket based on the options of the session handler """
        if not self.rtp_sock:
            return
        try:
            self.rtp_sock.close()
        except socket.error as e:
            self.log(f"Could not gracefully close socket: {e}")
            self.rtp_sock = None

        self.sender_info = None
        self.receiver_info = None

    def _rtp_listen(self, target_ip, target_port):
        """ Should be called in a thread. Listens for RTP messages from a target address. Rejects all other RTP messages """

        while self.session.state == self.session._CONNECTED:
            try:
                data, ret_addr = self.rtp_sock.recvfrom(self._buffsize)
                if ret_addr[0] != target_ip or ret_addr[1] != target_port:
                    self.log(f"Received RTP message from {ret_addr[0]}{ret_addr[1]} which is not the expected address. Discarding message.")
                rtp_message = RtpPacket()
                rtp_message.decode(data)
                
                # ensure bytes are in big-endian
                payload_bytes = rtp_message.getPayload()
                audio_data = np.frombuffer(payload_bytes, dtype='>i2')
                bytes_bigendian = audio_data.astype('i2').tobytes()

                self.player.push_rtp_payload(bytes_bigendian)

            except socket.timeout:
                pass
            except Exception as e:
                self.log(f"Could not decode RTP message: {e}")


        self.log("RTP listener has stopped.")

    def _send_audio_stream(self, filename):
        if self.player.is_playing:
            self.log(f"Cannot play audio {filename}: audio stream is already playing audio")
            return
        # start the audio player
        self.player.start()

        try:
            data, samplerate = sf.read(filename, dtype='int16')
        except sf.LibsndfileError as e:
            self.log(f'Failed to open file! {e}')
            return

        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        
        self.log(f"Streaming {filename} ({samplerate}Hz) to {remote_rtp_ip}:{remote_rtp_port}...")

        if not self.sender_info['ssrc']:
            self.sender_info['ssrc'] = random.randint(100000,999999)

        chunk_size = int(samplerate * SAMPLE_LENGTH_SEC) 
        interval = SAMPLE_LENGTH_SEC * 0.95  # a little faster than the actual thingy

        i = 0;
        chunk_indices = range(0, len(data), chunk_size)
        chunk_index = 0

        while chunk_index in chunk_indices and self.player.is_playing:
            audio_slice = data[chunk_index:chunk_index + chunk_size]
            chunk = audio_slice.astype('>i2').tobytes()

            rtp_pkt = RtpPacket()
            rtp_pkt.init(version=2,
                         padding=0,
                         extension=0,
                         cc=0,
                         seqnum=self.sender_info['seq'],
                         marker=0,
                         pt=int(self.session.rtp_codecs[0]),
                         ssrc=self.sender_info['ssrc'],
                         payload=chunk,
                         ts = self.sender_info['timestamp'])
            self.rtp_sock.sendto(rtp_pkt.encode(), (remote_rtp_ip, remote_rtp_port))

            time.sleep(interval)

            # increment this stuff for next iteration
            self.sender_info['seq'] = (self.sender_info['seq'] + 1) % (2**16)
            self.sender_info['timestamp'] = (self.sender_info['timestamp'] + chunk_size) % (2**32)

            i += 1
            chunk_index = chunk_indices[i]

        self.log("Audio streaming has ended.")

    def _stop_audio_stream(self):
        if not self.player.is_playing:
            self.logger("Cannot stop audio stream. Player is not playing any audio.")
            return

        self.player.stop()

    def close(self):
        if self.sip_sock:
            self.sip_sock.close()
        if self.rtp_sock:
            self.rtp_sock.close()
        if self.rtcp_sock:
            self.rtcp_sock.close()

    def log(self, message):
        """ A convenience function for printing/logging for this class """
        self.logger.debug(message)


if __name__ == "__main__":
    myip = '127.0.0.1'
    local_sip_port = 3200
    local_name = 'client_a'
    remote_sip_port = 3300
    remote_name = 'client_b'

    client_a = Client(myip, local_sip_port, username=local_name)
    client_b = Client(myip, remote_sip_port, username=remote_name)

    client_a.session.open()
    client_b.session.open()

    client_a.session.connect_to(myip, remote_sip_port, remote_name)

    filename = 'tox.wav'
    Thread(target=client_a._send_audio_stream, args=[filename], daemon=True).start()
