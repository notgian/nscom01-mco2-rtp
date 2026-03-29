import time
import re


class SipPacket:
    """Bare-bones implementation of an SIP packet following the specifications of RFC 3261. Only implements strictly necessary headers and features."""

    # "A valid SIP request formulated by a UAC MUST, 
    # at a minimum, contain the following header fields: 
    # To, From, CSeq, Call-ID, Max-Forwards, and Via"
    # also content-type and length bc sdp :)

    # Example:
    # INVITE sip:bob@192.0.2.2 SIP/2.0
    # Via: SIP/2.0/UDP 192.0.2.1:5060;branch=z9hG4bK776asdz2
    # Max-Forwards: 70
    # To: Bob <sip:bob@192.0.2.2>
    # From: Alice <sip:alice@192.0.2.1>;tag=1928301774
    # Call-ID: a84b4c76e66710@192.0.2.1
    # CSeq: 314159 INVITE
    # Content-Type: application/sdp
    # Content-Length: 142
    #
    # [sdp message data]

    # Request-Line   =  Method SP Request-URI SP SIP-Version CRLF
    # Request-URI    =  SIP-URI / SIPS-URI / absoluteURI
    # absoluteURI    =  scheme ":" ( hier-part / opaque-part )
    # hier-part      =  ( net-path / abs-path ) [ "?" query ]
    # net-path       =  "//" authority [ abs-path ]
    # abs-path       =  "/" path-segments

    SDP_CONTENT_TYPE = 'application/sdp'

    INVITE = 'INVITE'
    ACK = 'ACK'
    BYE = 'BYE'

    OK200 = "200 OK"  # technically not a method, but yeah, dw about it
    BUSY486 = "486 Busy Here"
    ERR500 = "500 SERVER ERROR"

    SIP_VERSION = 'SIP/2.0'
    TRANSPORT = "UDP"

    _VALID_METHODS = (INVITE, ACK, BYE)
    _VALID_RESPONSES = (OK200, BUSY486, ERR500)

    _MAX_FORWARDS = 70

    def __init__(self):
        self.message_type = None
        self.method = None
        self.src_username = None
        self.dest_username = None
        self.src_ip = None
        self.src_port = None
        self.dest_ip = None
        self.dest_port = None
        self.src_tag = None
        self.dest_tag = None
        
        self.response = None
        self.call_id = None
        self.cseq = None

        self.content = None
        self.content_type = None
        self.content_length = None

    def init(self, method, call_id, cseq, src_ip, src_port, dest_ip, dest_port, response=None, src_username='-', dest_username='-', src_tag=None, dest_tag=None, sdp_pkt:SdpPacket=None, **kwargs):
        if method not in SipPacket._VALID_METHODS:
            print("INVALID SIP PACKET: Invalid or unsupported method. Valid methods are " + ', '.join(SipPacket._VALID_METHODS))
            return

        if response and response not in SipPacket._VALID_RESPONSES:
            print("INVALID SIP PACKET: Invalid or unsupported response type. Valid methods are " + ', '.join(SipPacket._VALID_RESPONSES))
            return

        self.message_type = 'response' if response else 'request'
        self.method = method
        self.src_username = src_username
        self.dest_username = dest_username
        self.src_ip = src_ip
        self.src_port = src_port
        self.dest_ip = dest_ip
        self.dest_port = dest_port
        self.src_tag = src_tag
        self.dest_tag = dest_tag
        
        self.response = response
        self.call_id = call_id
        self.cseq = cseq

        if sdp_pkt:
            self.content = sdp_pkt.getAsText()
        else:
            self.content = None
        self.content_type = SipPacket.SDP_CONTENT_TYPE if sdp_pkt else None
        self.content_length = len(self.content) if sdp_pkt else 0

    def getAsText(self):
        sip_uri_dest = f'sip:{self.dest_username}@{self.dest_ip}:{self.dest_port}'
        sip_uri_src = f'sip:{self.src_username}@{self.src_ip}:{self.src_port}'

        reqres_line = f"{SipPacket.SIP_VERSION} {self.response}" if self.response \
                else f"{self.method} {sip_uri_dest} {SipPacket.SIP_VERSION}";

        lines = (
            reqres_line,
            f"Via: {SipPacket.SIP_VERSION}/{SipPacket.TRANSPORT} {self.src_ip}:{self.src_port}",
            f"From: <{sip_uri_src}>{';tag='+self.src_tag if self.src_tag else ''}",
            f"To: <{sip_uri_dest}>{';tag='+self.dest_tag if self.dest_tag else ''}",
            f"Max-Forwards: {SipPacket._MAX_FORWARDS}",
            f"Call-ID: {self.call_id}",
            f"CSeq: {self.cseq} {self.method}"
        )

        contents = (
                f"Content-Type: {self.content_type}",
                f"Content-Length: {len(self.content)}",
                "\r\n",
        ) if self.content else (
                "Content-Length: 0",
        )

        data = lines + contents
        return_data = '\r\n'.join(data) 
        if self.content:
            return_data += self.content
        return return_data

    def encode(self):
        """ Returns a UTF-8 encoded version of the SIP packet """
        return self.getAsText().encode('utf-8')

    def decode(self, byteStream):
        lines = byteStream.decode('utf-8').splitlines()
        data_line_start = None
        for i, line in enumerate(lines):
            # handle first line separately
            if i == 0:
                line_fields = line.split(' ')
                if line_fields[0] in self._VALID_METHODS:
                    self.message_type = 'request'
                    self.verision = line_fields[2]
                    self.request = None
                else:
                    self.message_type = 'response'
                    self.verision = line_fields[0]
                    self.response = f'{line_fields[1]} {line_fields[2]}'
                continue
            # Line is empty, we can assume that what should come after is the sdp content
            if line == '':
                data_line_start = i+1
                break
             
            field_name, field_values = line.split(':', 1) 
            field_name = field_name.strip()
            field_values = field_values.strip()

            if field_name == "Via":
                # nothing I want to get here
                pass
            elif field_name == "To": 
                vals = field_values.removeprefix("<sip:")
                sip_uri = vals[:vals.index('>')]
                self.dest_username, dest_addr = sip_uri.split('@')
                self.dest_ip, self.dest_port = dest_addr.split(':')

                options = field_values.split(';')[1:]
                for opt in options:
                    opt_name, opt_value = opt.split('=')
                    if opt_name.strip() == "tag":
                        self.dest_tag = opt_value.strip()
            elif field_name == "From": 
                vals = field_values.removeprefix("<sip:")
                sip_uri = vals[:vals.index('>')]
                self.src_username, src_addr = sip_uri.split('@')
                self.src_ip, self.src_port = src_addr.split(':')

                options = field_values.split(';')[1:]
                for opt in options:
                    opt_name, opt_value = opt.split('=')
                    if opt_name.strip() == "tag":
                        self.src_tag = opt_value.strip()
            elif field_name == "Call-ID":
                self.call_id = field_values.strip()
            elif field_name == "CSeq":
                vals = field_values.split(' ')
                self.cseq = vals[0]
                self.method = vals[1]
            elif field_name == "Content-Type":
                self.content_length = field_values.strip()
            elif field_name == "Content-Length":
                self.content_length = field_values.strip()
        
        if data_line_start is not None:
            self.content = '\r\n'.join(lines[data_line_start:])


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

    def __init__(self):
        pass

    def init(self, username:str, ip4addr:str, rtpport:int=7000, session_name:str=None):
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

    def getAsText(self):
        """ Returns the formatted packet as a string"""
        data_a = (
            f'v={self.version}',
            f'o={self.username} {self.sess_id} {self.sess_ver} {self.nettype} {self.addrtype} {self.address}',
            f's={self.session_name}',
            f't={self.start_time} {self.end_time}',
        )
        data_b = tuple([f"m={m['type']} {m['port']}/{m['port_count']} {m['proto']} {' '.join(m['fmt'])}" for m in self.media_streams])
        data = data_a + data_b
        return '\r\n'.join(data)

    def encode(self):
        """ Returns a UTF-8 encoded version of the SDP packet """
        return self.getAsText().encode('utf-8')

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
    sdp_packet = SdpPacket()
    sdp_packet.init('notgian', '127.0.0.1', session_name='notgian session')
    
    cid = '123456789'

    src_port = 5000
    dst_port = 6000

    print('\n\n'+'INVITE ================','\n\n')

    sip_packet1 = SipPacket()
    sip_packet1.init(method=SipPacket.INVITE,
                     call_id=cid, 
                     cseq=1,
                     src_ip='127.0.0.1',
                     src_port=src_port,
                     dest_ip='127.0.0.1',
                     dest_port=dst_port,
                     src_username='bob',
                     dest_username='alice',
                     src_tag='tag-a@bob',
                     sdp_pkt=sdp_packet)

    print(sip_packet1.getAsText())
    sip_packet2 = SipPacket()
    sip_packet2.decode(sip_packet1.encode())
    print('\n\n' + sip_packet2.getAsText())

    print('\n\n'+'200 OK ================','\n\n')
    sip_packet1 = SipPacket()
    sip_packet1.init(method=SipPacket.INVITE,
                     call_id=cid, 
                     cseq=1,
                     src_ip='127.0.0.1',
                     src_port=src_port,
                     dest_ip='127.0.0.1',
                     dest_port=dst_port,
                     src_username='bob',
                     dest_username='alice',
                     src_tag='tag-a@bob',
                     sdp_pkt=sdp_packet,
                     response=SipPacket.OK200,
                     dest_tag='tag-b@alice')

    print(sip_packet1.getAsText())
    sip_packet2 = SipPacket()
    sip_packet2.decode(sip_packet1.encode())
    print('\n\n' + sip_packet2.getAsText())

    print('\n\n'+'ACK ================','\n\n')
    sip_packet1 = SipPacket()
    sip_packet1.init(method=SipPacket.ACK,
                     call_id=cid, 
                     cseq=1,
                     src_ip='127.0.0.1',
                     src_port=src_port,
                     dest_ip='127.0.0.1',
                     dest_port=dst_port,
                     src_username='bob',
                     dest_username='alice',
                     src_tag='tag-a@bob',
                     dest_tag='tag-b@alice')

    print(sip_packet1.getAsText())
    sip_packet2 = SipPacket()
    sip_packet2.decode(sip_packet1.encode())
    print('\n\n' + sip_packet2.getAsText())

    print('\n\n'+'BYE ================','\n\n')
    sip_packet1 = SipPacket()
    sip_packet1.init(method=SipPacket.BYE,
                     call_id=cid, 
                     cseq=1,
                     src_ip='127.0.0.1',
                     src_port=dst_port,
                     dest_ip='127.0.0.1',
                     dest_port=src_port,
                     dest_username='bob',
                     src_username='alice',
                     dest_tag='tag-a@bob',
                     src_tag='tag-b@alice')

    print(sip_packet1.getAsText())
    sip_packet2 = SipPacket()
    sip_packet2.decode(sip_packet1.encode())
    print('\n\n' + sip_packet2.getAsText())

    print('\n\n'+'200 OK ================','\n\n')
    sip_packet1 = SipPacket()
    sip_packet1.init(method=SipPacket.BYE,
                     call_id=cid, 
                     cseq=1,
                     src_ip='127.0.0.1',
                     src_port=dst_port,
                     dest_ip='127.0.0.1',
                     dest_port=src_port,
                     dest_username='bob',
                     src_username='alice',
                     dest_tag='tag-a@bob',
                     src_tag='tag-b@alice')

    print(sip_packet1.getAsText())
    sip_packet2 = SipPacket()
    sip_packet2.decode(sip_packet1.encode())
    print('\n\n' + sip_packet2.getAsText())
