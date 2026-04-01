from sip import SdpPacket as sdp
from sip import SdpPacket as sdp
from sip import SipPacket as sip
from sip import SessionHandler
from audio import AudioPlayer
from threading import Thread
from rtp import RtpPacket

import signal
import curses
import time
import socket
import logging
import sys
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
        self.rtcp_packet_count = None
        self.rtcp_octet_count = None

        # rtcp report block data
        self.remote_ssrc = None

        self.expected_prior = 0    # for loss calc
        self.received_prior = 0

        self.rtcp_max_seq = 0

        self.rtcp_transit = 0
        self.rtcp_jitter = 0
        self.rtcp_lsr = 0
        self.rtcp_dlsr = 0

        self.sender_stats = {

        }

        self.reveiver_stats = {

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
        self.player.start()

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
        # self.rtp_sock.listen()

    def _on_disconnect(self):
        """ On connect, we create an RTP socket based on the options of the session handler """
        if not self.rtp_sock:
            return
        try:
            self.rtp_sock.close()
        except socket.error as e:
            self.log(f"Could not gracefully close socket: {e}")
            self.rtp_sock = None

    def _rtp_listen(self, target_ip, target_port):
        """ Should be called in a thread. Listens for RTP messages from a target address. Rejects all other RTP messages """

        while self.session.state == self.session._CONNECTED:
            try:
                data, ret_addr = self.rtp_sock.recvfrom(self._buffsize)
                if ret_addr[0] != target_ip or ret_addr[1] != target_port:
                    self.log(f"Received RTP message from {ret_addr[0]}{ret_addr[1]} which is not the expected address. Discarding message.")
                self.log('RECEIVED SOMETHING!')
                rtp_message = RtpPacket()
                rtp_message.decode(data)
                self.player.push_rtp_payload(rtp_message.getPayload())
            except socket.timeout:
                pass
            except Exception as e:
                self.log(f"Could not decode RTP message: {e}")


        self.log("RTP listener has stopped.")

    def _send_audio_stream(self):
        filename = 'tox.wav'
        data, samplerate = sf.read(filename, dtype='int16')

        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        
        print(f"Streaming {filename} to ({samplerate}Hz)...")

        chunk_size = int(samplerate * 0.02) # 20ms: 8000 * 0.02
        for i in range(0, len(data), chunk_size):
            chunk = data[i:i + chunk_size].tobytes()

            rtp_pkt = RtpPacket()
            rtp_pkt.init(version=2,
                         padding=0,
                         extension=1,
                         cc=2,
                         seqnum=1,
                         marker=1,
                         pt=1,
                         ssrc=1,
                         payload=chunk)

            self.rtp_sock.sendto(rtp_pkt.encode(), (remote_rtp_ip, remote_rtp_port))
            self.log('SENT SOMETHING')
            time.sleep(0.018)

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

    Thread(target=client_a._send_audio_stream, daemon=True).start()
    time.sleep(1)
    Thread(target=client_b._send_audio_stream, daemon=True).start()
