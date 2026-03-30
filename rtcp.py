import struct 
import socket

RTCP_VERSION = 2
PT_SENDER = 200
PT_RECEIVER = 201
RC_BLOCKS = 1  # set constant as our implementation only has one other end connected
SR_PACKET_LENGTH = 12  # see diagram of sender packet, 13 words (32 bit) minus 1
RR_PACKET_LENGTH = 7   # see diagram of sender packet, 8 words (32 bit) minus 1

class RtcpSendReport:
    """ Implementation of an RTCP Sender Report (SR) according to RFC 3550 Section 6.4.1. This implementation assumes that there is exactly one report block. No more, no less. Any deviation in the RTCP packet header/body format, and this implementation will not work. This implementation does not support multiple report blocks, so if you have more than one RTP stream you need to report about, kekw sad life."""

    def __init__(self):
        # Header
        self.version = RTCP_VERSION
        self.rc = RC_BLOCKS
        self.packet_type = PT_SENDER
        self.length = None  # dynamically set
        self.ssrc = None

        # sender info
        self.ntptime = None
        self.rtptime = None
        
        self.packet_count = None   # sender packet count
        self.octet_count = None    # sender octet count

        # report block
        self.ssrc_remote = None
        self.fraction_lost = None
        self.cum_pkts_lost = None
        self.highest_seq = None
        self.interarrival_jitter = None
        self.lsr = None
        self.dlsr = None

    def init(self, ssrc, ntptime, rtptime, packet_count, octet_count, ssrc_remote, fraction_lost, cum_pkts_lost, highest_seq, interarrival_jitter, lsr, dlsr):
        """ Initializes the fields of the RTCP packet. All fields are required and MUST be calculated before encoding them here. No input validation is performed so please do better -_-"""
        # Header
        self.version = RTCP_VERSION
        self.rc = RC_BLOCKS
        self.packet_type = PT_SENDER
        self.length = SR_PACKET_LENGTH
        self.ssrc = ssrc

        # sender info
        self.ntptime = ntptime
        self.rtptime = rtptime
        
        self.packet_count = packet_count   # sender packet count
        self.octet_count = octet_count     # sender octet count

        # report block
        self.ssrc_remote = ssrc_remote
        self.fraction_lost = fraction_lost 
        self.cum_pkts_lost = cum_pkts_lost
        self.highest_seq = highest_seq
        self.interarrival_jitter = interarrival_jitter
        self.lsr = lsr
        self.dlsr = dlsr

    def encode(self):
        """ Returns a byte-encoded stream of the data. """
        # header
        v_p_rc = (self.version << 6) | (0 << 5) | (self.rc)
        header = struct.pack('!BBHI', v_p_rc, self.packet_type, self.length, self.ssrc)
        sender_info = struct.pack('!QIII', self.ntptime, self.rtptime, self.packet_count, self.octet_count)

        loss_word = (self.fraction_lost << 24) | (self.cum_pkts_lost & 0x00FFFFFF)
        sender_block = struct.pack ('!IIIIII', self.ssrc_remote, loss_word, self.highest_seq, self.interarrival_jitter, self.lsr, self.dlsr)

        rtcp_data = header + sender_info + sender_block
        return rtcp_data

    def decode(self, byteStream):
        """ Decodes a byte stream and extracts the SR fields' data from it. No form of validation is done, so if you do something unexpected, then goodluck and godspeed to """
        # header length is always 8 bytes
        header = struct.unpack('!BBHI', byteStream[:8]) 
        v_p_rc = header[0]
        self.version = v_p_rc >> 6 & 0x03 # selecting only the 2 bytes of the version
        self.rc = v_p_rc & 0x1F  # selecting only the last 5 bytes
        self.packet_type = header[1]
        self.length = header[2]
        self.ssrc = header[3]
        
        # sender info total of 4 words (20 bytes)
        sender_info = struct.unpack('!QIII', byteStream[8:28])
        self.ntptime = sender_info[0]
        self.rtptime = sender_info[1]
        self.packet_count = sender_info[2]
        self.octet_count = sender_info[3]

        # sender_block is the rest of the packet
        sender_block = struct.unpack('!IIIIII', byteStream[28:])
        self.ssrc_remote = sender_block[0]
        loss_word = sender_block[1]
        self.fraction_lost = loss_word >> 24 & 0xFF # select only 1 byte
        self.cum_pkts_lost = loss_word & 0x00FFFFFF # select only 3 bytes
        self.highest_seq = sender_block[2]
        self.interarrival_jitter = sender_block[3]
        self.lsr = sender_block[4]
        self.dlsr = sender_block[5]


class RtcpRecvReport:
    def __init__(self):
        # Header
        self.version = RTCP_VERSION
        self.rc = RC_BLOCKS
        self.packet_type = PT_RECEIVER
        self.length = None  # dynamically set
        self.ssrc = None

        # report block
        self.ssrc_remote = None
        self.fraction_lost = None
        self.cum_pkts_lost = None
        self.highest_seq = None
        self.interarrival_jitter = None
        self.lsr = None
        self.dlsr = None

    def init(self, ssrc, ssrc_remote, fraction_lost, cum_pkts_lost, highest_seq, interarrival_jitter, lsr, dlsr):
        """ Initializes the fields of the RTCP packet. All fields are required and MUST be calculated before encoding them here. No input validation is performed so please do better -_-"""
        # Header
        self.version = RTCP_VERSION
        self.rc = RC_BLOCKS
        self.packet_type = PT_RECEIVER
        self.length = RR_PACKET_LENGTH
        self.ssrc = ssrc

        # report block
        self.ssrc_remote = ssrc_remote
        self.fraction_lost = fraction_lost 
        self.cum_pkts_lost = cum_pkts_lost
        self.highest_seq = highest_seq
        self.interarrival_jitter = interarrival_jitter
        self.lsr = lsr
        self.dlsr = dlsr

    def encode(self):
        """ Returns a byte-encoded stream of the data. """
        # header
        v_p_rc = (self.version << 6) | (0 << 5) | (self.rc)
        header = struct.pack('!BBHI', v_p_rc, self.packet_type, self.length, self.ssrc)

        loss_word = (self.fraction_lost << 24) | (self.cum_pkts_lost & 0x00FFFFFF)
        report_block = struct.pack ('!IIIIII', self.ssrc_remote, loss_word, self.highest_seq, self.interarrival_jitter, self.lsr, self.dlsr)

        rtcp_data = header + report_block
        return rtcp_data

    def decode(self, byteStream):
        """ Decodes a byte stream and extracts the SR fields' data from it. No form of validation is done, so if you do something unexpected, then goodluck and godspeed to """
        # header length is always 8 bytes
        header = struct.unpack('!BBHI', byteStream[:8]) 
        v_p_rc = header[0]
        self.version = v_p_rc >> 6 & 0x03 # selecting only the 2 bytes of the version
        self.rc = v_p_rc & 0x1F  # selecting only the last 5 bytes
        self.packet_type = header[1]
        self.length = header[2]
        self.ssrc = header[3]
        
        # report_block is the rest of the packet
        report_block = struct.unpack('!IIIIII', byteStream[8:])
        self.ssrc_remote = report_block[0]
        loss_word = report_block[1]
        self.fraction_lost = loss_word >> 24 & 0xFF # select only 1 byte
        self.cum_pkts_lost = loss_word & 0x00FFFFFF # select only 3 bytes
        self.highest_seq = report_block[2]
        self.interarrival_jitter = report_block[3]
        self.lsr = report_block[4]
        self.dlsr = report_block[5]

if __name__ == "__main__":
    # sr_pkt_a = RtcpSendReport()
    # sr_pkt_a.init(ssrc=1245356,
    #             ntptime=1231235,
    #             rtptime=21345,
    #             packet_count=200,
    #             octet_count=2555,
    #             ssrc_remote=88888888,
    #             fraction_lost=233,
    #             cum_pkts_lost=44,
    #             highest_seq=677,
    #             interarrival_jitter=23,
    #             lsr=121,
    #             dlsr=1231)
    #
    # sr_pkt_b = RtcpSendReport()
    # sr_pkt_b.decode(sr_pkt_a.encode())

    rr_pkt_a = RtcpRecvReport()
    rr_pkt_a.init(ssrc=1245356,
                  ssrc_remote=88888888,
                  fraction_lost=233,
                  cum_pkts_lost=44,
                  highest_seq=677,
                  interarrival_jitter=23,
                  lsr=121,
                  dlsr=1231)

    print(rr_pkt_a.encode())

    # b'\x81\xc9\x00\x0c\x00\x13\x00\xac\x05LV8\xe9\x00\x00,\x00\x00\x02\xa5\x00\x00\x00\x17\x00\x00\x00y\x00\x00\x04\xcf'

    rr_pkt_b = RtcpRecvReport()
    rr_pkt_b.decode(rr_pkt_a.encode())

    testsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    testsock.bind(('127.0.0.1', 0)) # testsock.sendto(sr_pkt_a.encode(), ('0.0.0.0', 80))
    # testsock.sendto(sr_pkt_b.encode(), ('0.0.0.0', 80))
    testsock.sendto(rr_pkt_a.encode(), ('0.0.0.0', 80))
    testsock.sendto(rr_pkt_b.encode(), ('0.0.0.0', 80))

    testsock.close()
