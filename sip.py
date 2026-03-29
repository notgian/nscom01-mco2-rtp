import time


class SipPacket:
    def __init__(self):
        pass

    def encode(self):
        pass

    def decode(self):
        pass

    ## potentially any getters here


class SdpPacket:
    """Bare-bones implementation of an SDP packet following the specifications of RFC 8866. For the most parts, implements only the mandatory fields.\n\nAn empty SdpPacket object can be initialized to populate the values of the packet after receiving it, or data can be provided to create an SDP packet that may be sent."""
    # int values have been made into strings for easier parsing
    # because SDP messages are formatted in utf-8
    VERSION = '0'
    NETTYPE = 'IN'
    ADDRTYPE = 'IP4'
    MEDIA_TYPE = "AUDIO"  # this project will only support audio media
    MEDIA_PROTO = "RTP/AVP"

    G711U = '0'
    G711A = '8'

    def __init__(self, username:str=None, ip4addr:str=None, rtpport:int=7000, session_name:str=None):
        # if initializing empty packet 
        if username is None and ip4addr is None:
            return

        if (username is None or ip4addr is None):
            print('INVALID SDP PACKET: username or ip4addr is missing! Format: SdpPacket(<username>, <ip4addr>')
            return

        # v=1
        self.version = SdpPacket.VERSION

        # o=<username> <sess-id> <sess-version> <nettype> <addrtype> <unicast-address>
        self.username = username
        self.sess_id = round(time.time())
        self.sess_ver = '1'
        self.nettype = SdpPacket.NETTYPE
        self.addrtype = SdpPacket.ADDRTYPE
        self.address = ip4addr

        # s=<session-name>
        self.session_name = session_name if session_name is not None else self.username

        # t=<start time> <stop time>
        # as this is a sort of on-demand call with no bounds,
        # start and stop will be set to 0
        self.start_time = '0'
        self.end_time = '0'
        
        # m=<media> <port>/<number of ports> <proto> <fmt> ...
        self.media_streams = [
            {
                "type": SdpPacket.MEDIA_TYPE,
                "port": str(rtpport), 
                "port_count": '1',  # only one RTP stream.
                "proto": SdpPacket.MEDIA_PROTO,
                "fmt": [SdpPacket.G711U, SdpPacket.G711A]
            }
        ]

    def encode(self):
        """ Returns a UTF-8 encoded version of the SDP packet """
        data_a = (
            f'v={self.version}',
            f'o={self.username} {self.sess_id} {self.sess_ver} {self.nettype} {self.addrtype} {self.address}',
            f's={self.session_name}',
            f't={self.start_time} {self.end_time}',
        )
        data_b = tuple([f"m={m['type']} {m['port']}/{m['port_count']} {m['proto']} {' '.join(m['fmt'])}" for m in self.media_streams])
        data = data_a + data_b
        return '\n'.join(data).encode('utf-8')

    def decode(self, byteStream):
        lines = byteStream.decode('utf-8').splitlines()
        
        self.media_streams = []
        for line in lines:
            if line[0] == 'v':
                self.version = line[2:].strip()
            if line[0] == 'o': 
                fields = line[2:].strip().split(' ')
                self.username = fields[0]
                self.sess_id = fields[1]
                self.sess_ver = fields[2]
                self.nettype = fields[3]
                self.addrtype = fields[4]
                self.address = fields[5]
            if line[0] == 's':
                self.session_name = line[2:].strip()
            if line[0] == 't': 
                fields = line[2:].strip().split(' ')
                self.start_time = fields[0]
                self.end_time = fields[1]
            if line[0] == 'm':
                fields = line[2:].strip().split(' ')
                media_desc = dict()
                media_desc['type'] = fields[0]
                media_desc['port'] = fields[1].split('/')[0]
                media_desc['port_count'] = fields[1].split('/')[1]
                media_desc['proto'] = fields[2]
                media_desc['fmt'] = fields[3:]
                self.media_streams.append(media_desc)

if __name__ == "__main__":
    pkt_a = SdpPacket('notgian', '127.0.0.1', session_name='notgian session')
    pkt_a_bytes = pkt_a.encode()
    print(pkt_a_bytes.decode('utf-8'))

    print('\n')

    pkt_b = SdpPacket()
    pkt_b.decode(pkt_a_bytes)
    pkt_b_bytes = pkt_b.encode()
    print(pkt_b_bytes.decode('utf-8'))

