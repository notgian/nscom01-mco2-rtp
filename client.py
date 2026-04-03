from sip import SessionHandler
from audio import AudioPlayer, MicRecorder, SAMPLE_LENGTH_SEC
from rtp import RtpPacket
from rtcp import RtcpSendReport, RtcpRecvReport, PT_SENDER, PT_RECEIVER
from threading import Thread
from math import floor

import signal
import time
import socket
import logging
import sys
import random
import numpy as np
import soundfile as sf

class Client:
    def __init__(self, myip, sip_port, username='Annonymous', logger=None):
        self.session = SessionHandler(src_ip=myip,
                                      src_port=sip_port,
                                      username=username,
                                      on_connect_cb=self._on_connect,
                                      on_disconnect_cb=self._on_disconnect)

        self.rtp_sock = None
        self.rtcp_sock = None

        # rtp variables
        self.rtp_ssrc = None
        self.rtp_seq_num = None
        self.rtp_timestamp = None

        self._reset_rtp_info()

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
        self.recorder = MicRecorder(sample_rate=8000)
        self.sending_audio = False

        # other options
        self._buffsize = 2048
        self._timeout = 0.5

        self.logger.debug('Client Initialized')

    def _on_connect(self):
        """ On connect, we create an RTP socket based on the options of the session handler """
        self.log(f"{self.session.local_rtp_ip}:{self.session.local_rtp_port}")

        local_rtp_ip = self.session.local_rtp_ip
        local_rtp_port = self.session.local_rtp_port
        local_rtcp_port = self.session.local_rtp_port + 2

        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        remote_rtcp_port = self.session.remote_rtp_port + 2
        
        self.log("Creating RTP socket...")
        try: 
            self.rtp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.rtp_sock.settimeout(self._timeout)
            self.rtp_sock.bind((local_rtp_ip, local_rtp_port)) 
        except socket.error as e:
            self.log(f"Failed to create or bind socket: {e}")
            self.rtp_sock = None

        self.log("Creating RTCP socket...")
        try: 
            self.rtcp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.rtcp_sock.settimeout(self._timeout)
            self.rtcp_sock.bind((local_rtp_ip, local_rtcp_port)) 
        except socket.error as e:
            self.log(f"Failed to create or bind socket: {e}")
            self.rtcp_sock = None

        if not self.sender_info['ssrc']:
            self.sender_info['ssrc'] = random.randint(100000,999999)
            self.receiver_info['ssrc'] = random.randint(100000,999999)


        self.log("Initializing audio player...")
        self.player = AudioPlayer(sample_rate=8000)
        self.player.start()

        self.log(f"Listening on RTP socket @ {local_rtp_ip}:{local_rtp_port}")
        Thread(target=self._rtp_listen, args=[remote_rtp_ip, remote_rtp_port], daemon=True).start()
        self.log(f"Listening on RTCP socket @ {local_rtp_ip}:{local_rtcp_port}")
        self.rtcp_send_interval = 5
        Thread(target=self._rtcp_listen, args=[remote_rtp_ip, remote_rtcp_port], daemon=True).start()
        self.log("Starting RTCP message scheduler")
        Thread(target=self._rtcp_reporter, args=[remote_rtp_ip, remote_rtcp_port], daemon=True).start()

    def _on_disconnect(self):
        """ Reset stuff """
        if self.rtp_sock:
            try:
                self.rtp_sock.close()
                self.rtp_sock = None
            except socket.error as e:
                self.log(f"Could not gracefully close RTP socket: {e}")
                self.rtp_sock = None
        if self.rtcp_sock:
            try:
                self.rtcp_sock.close()
                self.rtcp_sock = None
            except socket.error as e:
                self.log(f"Could not gracefully close RTCP socket: {e}")
                self.rtcp_sock = None
        if self.player:
            self.player.stop()
        self._stop_sending_audio()

        self._reset_rtp_info()

    def _reset_rtp_info(self):
        self.sender_info = {
            "seq": 0,
            "timestamp": 0,
            "ssrc": None,

            "packet_count": 0,
            "octet_count": 0,
            "ntptime": 0,
        }

        self.receiver_info = {
            "seq": 0,
            "timestamp": 0,
            "ssrc": None,
            "base_seq": None,

            "received": 0,
            "last_arrival_time": None,
            "cycles": 0,
            "max_seq": 0,

            "ssrc_remote": None,

            # these are ONLY calculated when
            # creating the RTCP packet

            "highest_ext_seq": 0,

            "expected": 0,
            "cum_pkts_lost": 0,

            "fraction_lost": 0,
            "interarrival_jitter": 0,

            "lsr": 0,
            "dlsr": 0,

            "last_sr_time": None,
            
            "last_rtp_time": None,
            "last_arrival_time": None,
            "last_transmit": None,

            "last_received": 0,
            "last_highest_ext_seq": 0,
        }

        self.received_stats = {
            "sender": { # SR sent to receiver
                "ntptime": None,
                "rtptime": None,
                "packet_count": None,
                "octet_count": None,
            },
            "receiver": {  # RR sent to sender
                "fraction_lost": None,
                "cum_pkts_lost": None,
                "highest_seq": None,
                "interarrival_jitter": None,
                "lsr": None,
                "dlsr": None,
            }
        }

    def _update_sender_stats(self, rtp_pkt):
        si = self.sender_info 

        si["packet_count"] += 1
        si["octet_count"] += len(rtp_pkt.encode())
        si["ntptime"] = time.time()

    def _update_receiver_stats(self, rtp_pkt):
        ri = self.receiver_info
        arrival_time = time.time()
        rtp_time = rtp_pkt.timestamp()

        if ri["base_seq"] is None:
            seq = rtp_pkt.seqNum()
            ri["base_seq"] = seq
            ri["max_seq"] = seq
            ri["last_received"] = 0
            ri["last_highest_ext_seq"] = seq - 1
            ri["last_rtp_time"] = rtp_pkt.timestamp()

        if ri["ssrc_remote"] is None:
            ri["ssrc_remote"] = rtp_pkt.ssrc()

        ri["received"] += 1

        seq = rtp_pkt.seqNum()
        if (ri["max_seq"] - seq) > 32768:
            ri["cycles"] += 1
            ri["max_seq"] = seq
        elif seq > ri["max_seq"]:
            ri["max_seq"] = seq

        current_transit = (arrival_time * self.player.sample_rate)  - rtp_time
        if ri["last_transmit"] is not None:
            diff = abs(current_transit - ri["last_transmit"])
            ri["interarrival_jitter"] += ( diff - ri["interarrival_jitter"] ) / 16
        ri["last_transmit"] = current_transit

    def _generate_receiver_report(self):
        """ Must Be called before sending the receiver report """
        ri = self.receiver_info

        ri["highest_ext_seq"] = (ri["cycles"] << 16) | ri["max_seq"]

        ri["cum_pkts_lost"] = (ri["highest_ext_seq"] - ri["base_seq"] + 1) - ri["received"]

        expected_interval = ri["highest_ext_seq"] - ri["last_highest_ext_seq"]
        recv_interval = ri["received"] - ri["last_received"]
        lost_interval = expected_interval - recv_interval
        ri["fraction_lost"] = floor(lost_interval / expected_interval * 256)

        ri["dlsr"] = (time.time() - ri["last_sr_time"]) * 65536 if ri['last_sr_time'] is not None else 0

    def _rtp_listen(self, target_ip, target_port):
        """ Should be called in a thread. Listens for RTP messages from a target address. Rejects all other messages """
        while self.session.state == self.session._CONNECTED and self.rtp_sock:
            try:
                data, ret_addr = self.rtp_sock.recvfrom(self._buffsize)
                if ret_addr[0] != target_ip or ret_addr[1] != target_port:
                    self.log(f"Received message from {ret_addr[0]}{ret_addr[1]} which is not the expected address. Discarding message.")
                rtp_message = RtpPacket()
                rtp_message.decode(data)
                
                # ensure bytes are in big-endian
                payload_bytes = rtp_message.getPayload()
                audio_data = np.frombuffer(payload_bytes, dtype='>i2')
                bytes_bigendian = audio_data.astype('i2').tobytes()

                self._update_receiver_stats(rtp_message)

                self.player.push_rtp_payload(bytes_bigendian)

            except socket.timeout:
                pass
            except OSError:
                self.log("RTP Socket has been closed.")
            except Exception as e:
                self.log(f"Could not decode RTP message: {e}")

        self.log("RTP listener has stopped.")

    def _rtcp_reporter(self, target_ip, target_port):
        """ Should be called in a thread. Constructs and sends RTCP messages. """
        while self.session.state == self.session._CONNECTED and self.rtcp_sock:
            si = self.sender_info
            ri = self.receiver_info

            if self.sender_info["packet_count"] > 0: # indicates host is sending stuff
                rtptime = int(si['init_timestamp'] + ((time.time() - si['init_time']) * self.player.sample_rate))
                sr = RtcpSendReport()
                sr.init(
                    ssrc=si['ssrc'],
                    ntptime=int(time.time()),
                    rtptime=rtptime,
                    packet_count=si['packet_count'],
                    octet_count=si['octet_count']
                )
                self.log(f'Sending a Sender Report to {target_ip}:{target_port}')
                self.rtcp_sock.sendto(sr.encode(), (target_ip, target_port))
            
            if self.receiver_info["received"] > 0: # indicates host is receiving stuff
                self._generate_receiver_report()
                rr = RtcpRecvReport()
                rr.init(
                    ssrc=ri['ssrc'],
                    ssrc_remote=ri['ssrc_remote'],
                    fraction_lost=ri['fraction_lost'],
                    cum_pkts_lost=ri['cum_pkts_lost'],
                    highest_seq=ri['highest_ext_seq'],
                    interarrival_jitter=int(ri['interarrival_jitter']),
                    lsr=ri['lsr'],
                    dlsr=int(ri['dlsr'])
                )
                self.log(f'Sending a Receiver Report to {target_ip}:{target_port}')
                self.rtcp_sock.sendto(rr.encode(), (target_ip,target_port))

            time.sleep(self.rtcp_send_interval)


    def _rtcp_listen(self, target_ip, target_port):
        """ Should be called in a thread. Listens for RTCP messages from a target address. Rejects all other messages """
        while self.session.state == self.session._CONNECTED:
            try:
                data, ret_addr = self.rtcp_sock.recvfrom(self._buffsize)

                if ret_addr[0] != target_ip or ret_addr[1] != target_port:
                    self.log(f"Received message from {ret_addr[0]}{ret_addr[1]} which is not the expected address. Discarding message.")

                packet_type = data[1]

                rtcp_message = RtcpSendReport() if packet_type == PT_SENDER else \
                                RtcpRecvReport()

                rtcp_message.decode(data)

                if packet_type == PT_SENDER:
                    self.receiver_info['lsr'] = 0 if self.receiver_info['last_sr_time'] is None else (self.receiver_info['last_sr_time'] >> 16) & 0xFFFFFFFF
                    self.receiver_info['last_sr_time'] = int(time.time())
                    self.received_stats["sender"]["ntptime"] = rtcp_message.ntptime
                    self.received_stats["sender"]["rtptime"] = rtcp_message.rtptime
                    self.received_stats["sender"]["packet_count"] = rtcp_message.packet_count
                    self.received_stats["sender"]["octet_count"] = rtcp_message.octet_count
                elif packet_type == PT_RECEIVER:
                    self.received_stats["receiver"]["fraction_lost"] = rtcp_message.fraction_lost
                    self.received_stats["receiver"]["cum_pkts_lost"] = rtcp_message.cum_pkts_lost
                    self.received_stats["receiver"]["highest_seq"] = rtcp_message.highest_seq
                    self.received_stats["receiver"]["interarrival_jitter"] = rtcp_message.interarrival_jitter
                    self.received_stats["receiver"]["lsr"] = rtcp_message.lsr
                    self.received_stats["receiver"]["dlsr"] = rtcp_message.dlsr

            except socket.timeout:
                pass
            except OSError:
                self.log("RTCP Socket has been closed.")
            except Exception as e:
                self.log(f"Could not decode RTCP message: {e}")

        self.log("RTCP listener has stopped.")

    def _send_audio_stream_handler(self, data, chunk_size, remote_rtp_ip, remote_rtp_port, interval):
        i = 0;
        chunk_indices = range(0, len(data), chunk_size)
        chunk_index = 0
        while chunk_index in chunk_indices and self.sending_audio:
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
            self._update_sender_stats(rtp_pkt)

            time.sleep(interval)

            # increment this stuff for next iteration
            self.sender_info['seq'] = (self.sender_info['seq'] + 1) % (2**16)
            self.sender_info['timestamp'] = (self.sender_info['timestamp'] + chunk_size) % (2**32)

            i += 1
            chunk_index = chunk_indices[i]

        self.log("Audio streaming has ended.")

    def _send_audio_stream(self, filename):
        if self.sending_audio:
            self.log("Cannot send audio. Audio stream is already sending audio")
            return
        self.sending_audio = True
        # TODO: find where to set the sending audio to false

        try:
            data, samplerate = sf.read(filename, dtype='int16')
        except sf.LibsndfileError as e:
            self.log(f'Failed to open file! {e}')
            return

        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        
        self.log(f"Streaming {filename} ({samplerate}Hz) to {remote_rtp_ip}:{remote_rtp_port}...")

        chunk_size = int(samplerate * SAMPLE_LENGTH_SEC) 
        interval = SAMPLE_LENGTH_SEC * 0.95  # a little faster than the actual thingy

        # choose random starting rtp timestamp
        self.sender_info['init_timestamp'] = random.randint(0, 2147483647)
        self.sender_info['init_time'] = time.time()
        self.sender_info['timestamp'] = self.sender_info['init_timestamp']

        Thread(
            target=self._send_audio_stream_handler,
            daemon=True,
            args=[data, chunk_size, remote_rtp_ip, remote_rtp_port, interval]
        ).start()


    def _send_mic_stream(self):
        if self.sending_audio:
            self.log("Cannot send audio. Audio stream is already sending audio")
            return
        self.sending_audio = True

        self.sender_info['init_timestamp'] = random.randint(0, 2147483647)
        self.sender_info['init_time'] = time.time()
        self.sender_info['timestamp'] = self.sender_info['init_timestamp']


        samplerate = 44100
        remote_rtp_ip = self.session.remote_rtp_ip
        remote_rtp_port = self.session.remote_rtp_port
        chunk_size = int(samplerate * SAMPLE_LENGTH_SEC) 

        def send_rtp(payload):
            audio_data = np.frombuffer(payload, dtype='>i2')
            chunk = audio_data.astype('i2').tobytes()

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
            self._update_sender_stats(rtp_pkt)
            # increment this stuff for next iteration
            self.sender_info['seq'] = (self.sender_info['seq'] + 1) % (2**16)
            self.sender_info['timestamp'] = (self.sender_info['timestamp'] + chunk_size) % (2**32)

        self.recorder.start(send_rtp)

    def _stop_sending_audio(self):
        if not self.sending_audio:
            self.log("Cannot stop audio sending. Player is not sending any audio.")
            return
        self.sending_audio = False
        self.recorder.is_recording = False

    def _stop_audio_stream(self):
        if not self.player.is_playing:
            self.log("Cannot stop audio stream. Player is not playing any audio.")
            return
        self.sending_audio = False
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
    time.sleep(0.5)
    client_b = Client(myip, remote_sip_port, username=remote_name)
    time.sleep(0.5)

    client_a.session.open()
    time.sleep(0.5)
    client_b.session.open()
    time.sleep(0.5)

    client_a.session.connect_to(myip, remote_sip_port, remote_name)
    time.sleep(0.5)

    client_a._send_audio_stream('tox.wav')
    time.sleep(10)

    # filename = 'tox.wav'
    # Thread(target=client_a._send_audio_stream, args=[filename], daemon=True).start()

    # time.sleep(5)
    # client_a._stop_sending_audio()
    # time.sleep(5)
    # Thread(target=client_a._send_audio_stream, args=[filename], daemon=True).start()
