import time
import socket
import uuid
from threading import Thread
import logging
import traceback
import sys

class SipPacket:
    """Bare-bones implementation of an SIP packet following the specifications of RFC 3261. Only implements strictly necessary headers and features."""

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

    def init(self, method, call_id, cseq, src_ip, src_port, dest_ip, dest_port, response=None, src_username='Annonymous', dest_username='-', src_tag=None, dest_tag=None, sdp_pkt:SdpPacket=None, **kwargs):
        """ used to initialize the values of the different fields. """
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

        self.sdp_pkt = sdp_pkt

        if sdp_pkt:
            self.content = sdp_pkt.getAsText()
        else:
            self.content = None
        self.content_type = SipPacket.SDP_CONTENT_TYPE if sdp_pkt else None
        self.content_length = len(self.content) if sdp_pkt else 0

    def getAsText(self):
        """ Returns the formatted packet as a string"""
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
        return_data += '\r\n\r\n'
        return return_data

    def encode(self):
        """ Returns a UTF-8 encoded version of the SIP packet """
        return self.getAsText().encode('utf-8')

    def decode(self, byteStream):
        """ reads the packet information from a byte stream """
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
            self.sdp_pkt = SdpPacket()
            self.sdp_pkt.decode(self.content.encode('utf-8'))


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
        """ used to initialize the values of the different fields. """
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
        """ reads the packet information from a byte stream """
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


class SessionHandler:
    # Session states
    _CLOSED = 1       # not listening or connected in any capacity.
    _IDLE = 2         # listeing, but not connected
    _CONNECTED = 3    # connected 

    _LOG_MARKER = "SESSION HANDLER"

    def __init__(self, src_ip, src_port, username='Annonymous', on_connect_cb=None, on_disconnect_cb=None):
        self.local_ip = src_ip
        self.local_port = src_port
        self.local_username = username
        self.local_tag = uuid.uuid4().hex[:12]

        self.remote_ip = None
        self.remote_port = None
        self.remote_username = None
        self.remote_tag = None

        self.sock = None
        
        # CLOSED, IDLE, CONNECTED
        self.state = self._CLOSED

        self.reset()
       
        # for a callback function on connect/disconnect
        self.on_connect = on_connect_cb
        self.on_disconnect = on_disconnect_cb

        # other options
        self.sock_timeout = 3    # note: yes this is seconds, you forgetful bum
        self.recv_buffer = 2048

        sip_logger = logging.getLogger(f'sip-logger-{self.local_username}@{self.local_ip}:{self.local_port}')
        if not sip_logger.handlers:
            sip_logger.setLevel(logging.DEBUG)
            handler = logging.StreamHandler(sys.stdout)
            handler.setLevel(logging.DEBUG)

            handler.setFormatter(logging.Formatter(
                f'[%(asctime)s] [%(levelname)s] [<{self.local_username}@{self.local_ip}:{self.local_port}> IN %(threadName)s] %(message)s',
                datefmt='%H:%M:%S'
            ))
            sip_logger.addHandler(handler)

        self.sip_logger = sip_logger

        self.sip_logger.debug('Created Session Handler!')

    def connect_to(self, dest_ip, dest_port, dest_username='Annonymous'):
        """ Attempts to connect to another host. Only sends the message. Does not handle the logic to wait for the connection. Does not set the call attributes. The call attributes are only updated upon receiving the receipt of the 200 OK."""
        if self.sock is None:
            self.log("No SIP socket. Please open one first.")
            return
        
        # construct an SDP packet
        rtp_port = self.find_port_pair(40000,50000)
        sdp_pkt = SdpPacket()
        sdp_pkt.init(username=self.local_username, 
                     ip4addr=self.local_ip, 
                     rtpport=rtp_port, 
                     session_name=f'{self.local_username} & {dest_username}')

        # then construct an SIP packet
        call_id = f"{str(uuid.uuid4())}@{self.local_ip}"
       
        sip_pkt = SipPacket()
        sip_pkt.init(
            method=SipPacket.INVITE,
            call_id=call_id,
            cseq=self.curr_cseq,
            src_ip=self.local_ip,
            src_port=self.local_port,
            dest_ip=dest_ip,
            dest_port=dest_port,
            src_username=self.local_username,
            dest_username=dest_username,
            src_tag=self.local_tag,
            sdp_pkt=sdp_pkt
        )

        self.log(f'Attempting to connect to <{dest_username}@{dest_ip}:{dest_port}>')
        self.sock.sendto(sip_pkt.encode(), (dest_ip, dest_port))
        
        self.last_msg = sip_pkt

        # set local rtp stream info now.
        self.local_rtp_ip = self.local_ip
        self.local_rtp_port = rtp_port
        # not saving the media codecs yet, since it will depend on what we get back

    def send_disconnect(self):
        """ Sends a BYE message and gets ready to close the SIP socket"""
        if self.sock is None:
            self.log("No SIP socket. Please open one first.")
            return
        if self.state != self._CONNECTED:
            self.log("No active connection. Cannot disconnect.")
            return

        sip_bye = SipPacket()
        sip_bye.init(
            method          = SipPacket.BYE,
            call_id         = self.call_id,
            cseq            = self.curr_cseq,
            src_ip          = self.local_ip,
            src_port        = self.local_port,
            dest_ip         = self.remote_ip,
            dest_port       = self.remote_port,
            src_username    = self.local_username,
            dest_username   = self.remote_username,
            src_tag         = self.local_tag,
            dest_tag        = self.remote_tag,
        )
        
        self.last_msg = sip_bye
        self.sock.sendto(sip_bye.encode(), (self.remote_ip, self.remote_port))
        self.log(f"Disconnecting from <{self.remote_username}@{self.remote_ip}:{self.remote_port})>")

        # wait for a bit then teardown the connection
        def wait_and_teardown():
            if self.state != self._CONNECTED: return
            time.sleep(self.sock_timeout)
            self.state = self._IDLE
            self.reset()
            if self.on_disconnect: self.on_disconnect()

        Thread(target=wait_and_teardown, daemon=True).start()

    def open(self):
        """ Opens an SIP socket if not open yet, and starts listening """
        if self.sock is None:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.settimeout(self.sock_timeout)
            self.sock.bind((self.local_ip, self.local_port))
        
        self.state = self._IDLE

        def listen():
            self.log(f'Started listening on {self.local_ip}:{self.local_port}')
            while self.state != self._CLOSED and self.sock:
                try:
                    data, ret_addr = self.sock.recvfrom(self.recv_buffer)
                    self._handle_message(data, ret_addr)
                except socket.timeout:
                        continue
                except Exception as err:
                    self.log(f'Unexpected Exception: {err}')
                    traceback.print_exc()
                    break
            self.log('Listening has stopped!')
        Thread(name=self.local_username + ' Thread', target=listen, daemon=False).start()

    def close(self):
        """ Closes the SIP socket. Note that this is NOT a graceful disconnect and does not care whether there is an ongoing connection. """
        self.log("FORCEFULLY CLOSING SOCKET FOR THIS SESSION HANDLER")
        self.sock.close()
        self.reset()

    def reset(self):
        """ Resets the attributes after a disconnect. Does not set the state. """
        self.remote_ip = None
        self.remote_port = None
        self.remote_username = None
        self.remote_tag = None

        self.sock = None
        
        # indicates the last sent message. Set to none once responded to or when no longer awaiting the message.
        self.last_msg = None

        # sip things
        self.curr_cseq = 1
        self.call_id = None

        # sip-rtp things: only set after connection
        self.local_rtp_ip = None
        self.local_rtp_port = None
        self.remote_rtp_ip = None
        self.remote_rtp_port = None
        self.rtp_codecs = None

    def log(self, message):
        """ A convenience function for printing/logging for this class """
        self.sip_logger.debug(message)
        # print(f"[{self._LOG_MARKER}]", message)
    
    # =========================
    #
    #   Message Handlers
    #
    # =========================
        
    def _handle_message(self, message_bytes, ret_addr):
        """ Handles the processing of received SIP messages. Only does verification and hands it off to a message multiplexer to figure out what to do. """
        try:
            sip_res = SipPacket()
            sip_res.decode(message_bytes)
        except:
            self.log("Could not decode message. Possibly received a non-valid SIP packet.")
            return
        
        # check if from a different source if applicable
        if self.remote_ip and self.remote_port and (self.remote_ip != ret_addr[0] or self.remote_port != ret_addr[1]):
            self.log("Received message from an unexpected source. Discarding.")
            return

        # if connected, check signature and sequence
        if self.state == self._CONNECTED:
            # determine which tags are the remote and local tag, for when sender/receiver switch
            if sip_res.dest_ip == self.local_ip:
                local_tag = sip_res.dest_tag
                remote_tag = sip_res.src_tag
            elif sip_res.src_ip == self.local_ip:
                local_tag = sip_res.src_tag
                remote_tag = sip_res.dest_tag

            # call_id
            if sip_res.call_id != self.call_id:
                self.log("Received message with unmatched Call-ID. Discarding.")
                return
            # local tag
            if local_tag != self.local_tag:
                self.log("Received message with unmatched local tag. Discarding.")
                return
            # remote tag
            if remote_tag != self.remote_tag:
                self.log("Received message with unmatched remote tag. Discarding.")
                return
            pass 

            # check seq, and what it is responding to
            # if not connected, we don't care abt the seq, the receiver, 
            # will adjust to the sender's seq and treat it as a new call
            if int(sip_res.cseq) != self.curr_cseq:
                self.log("Received out-of-order cseq. Discarding")
                return
            # ONLY for receiving a response. Checks if responding to the right method.
            # we don't care if we receive a message w/ a diff method if it's a request
            # bc it may mean it's a new type of request
            if self.last_msg and sip_res.response and self.last_msg.method != sip_res.method:
                self.log("Received response to a different method. Discarding")
                self.log(f"{self.last_msg.method} {sip_res.method}")
                return
        
        # if all good, hand off to message mux
        self._message_mux(sip_res, ret_addr)

    def _message_mux(self, sip_res, ret_addr):
        """ Multiplexer for the received message. Hands it off to the appropriate handler functions in this class """
        message_type = "response" if sip_res.response else "request"

        if message_type == "request":
            if sip_res.method == SipPacket.INVITE:
                self.log('Handling INVITE message')
                self._handle_invite(sip_res, ret_addr)
            elif sip_res.method == SipPacket.ACK:
                self.log('Handling ACK message')
                self._handle_ack(sip_res, ret_addr)
            elif sip_res.method == SipPacket.BYE:
                self.log('Handling BYE message')
                self._handle_bye(sip_res, ret_addr)
            else:
                self.log("Received message with unsupported method. Discarding")
                return
        
        # receipt of a response means there MUST be a last message.
        # the code here will run under that assumption
        if message_type == "response":
            self.log('Handling response message ' + sip_res.response)
            if sip_res.response == SipPacket.OK200:
                self._handle_res_ok(sip_res, ret_addr)
            # these others might effectively be dead code but eh
            elif sip_res.response == SipPacket.BUSY486:
                self._handle_res_busy(sip_res, ret_addr)
            elif sip_res.response == SipPacket.ERR500:
                self._handle_res_err(sip_res, ret_addr)
            else:
                self.log("Received message with unsupported response type. Discarding")
                return

        # take appropriate action

    def _handle_invite(self, sip_res, ret_addr):
        # construct an SDP packet
        rtp_port = self.find_port_pair(50000, 60000)
        sdp_pkt = SdpPacket()
        sdp_pkt.init(username=self.local_username, 
                     ip4addr=self.local_ip, 
                     rtpport=rtp_port, 
                     session_name=f'{self.local_username} & {sip_res.src_username}')

        # then construct an SIP packet
        dest_tag = uuid.uuid4().hex[:12]
       
        sip_200ok = SipPacket()
        sip_200ok.init(
            # mirror these from the invite
            method          = sip_res.method,
            call_id         = sip_res.call_id,
            cseq            = sip_res.cseq,
            src_ip          = sip_res.src_ip,
            src_port        = sip_res.src_port,
            dest_ip         = sip_res.dest_ip,
            dest_port       = sip_res.dest_port,
            src_username    = sip_res.src_username,
            dest_username   = sip_res.dest_username,
            src_tag         = sip_res.src_tag,
            # new fields 
            dest_tag        = dest_tag,
            sdp_pkt         = sdp_pkt,
            response        = SipPacket.OK200
        )

        # save received rtp info. Since SHOULD only be 
        # one media stream we can just get index 0
        self.remote_rtp_ip = ret_addr
        self.remote_rtp_port = sip_res.sdp_pkt.media_streams[0]["port"]
        self.rtp_codecs = sip_res.sdp_pkt.media_streams[0]["fmt"]

        # save local rtp info
        self.local_rtp_ip = self.local_ip
        self.local_rtp_port = rtp_port

        self.sock.sendto(sip_200ok.encode(), ret_addr)
        self.last_msg = sip_200ok # to later save the info on receipt of the ack

    def _handle_ack(self, sip_res, ret_addr):
        """ Used to finally save the info of the connection. Indicates the connection has been established """
        if not self.last_msg or not self.last_msg.response or self.last_msg.response != SipPacket.OK200:
            self.log("Last message sent was not a 200 OK response to an invite. Disregarding this ACK message")

        self.remote_ip          = sip_res.src_ip
        self.remote_port        = int(sip_res.src_port)
        self.remote_username    = sip_res.src_username
        self.remote_tag         = sip_res.src_tag
        self.local_tag          = self.last_msg.dest_tag
        
        # update connection state and sip data
        self.call_id = sip_res.call_id
        self.curr_cseq += 1
        self.state = self._CONNECTED
        self.log(f'Successfully connected to <{self.remote_username}@{self.remote_ip}:{self.remote_port}>')
        if self.on_connect: self.on_connect()
    def _handle_bye(self, sip_res, ret_addr):
        sip_okbye = SipPacket()
        sip_okbye.init(
            # mirror these from the invite
            method          = SipPacket.BYE,
            call_id         = self.call_id,
            cseq            = self.curr_cseq,
            src_ip          = self.local_ip,
            src_port        = self.local_port,
            dest_ip         = self.remote_ip,
            dest_port       = self.remote_port,
            src_username    = self.local_username,
            dest_username   = self.remote_username,
            src_tag         = self.local_tag,
            dest_tag        = self.remote_tag,
            response        = SipPacket.OK200
        )

        self.sock.sendto(sip_okbye.encode(), (self.remote_ip, self.remote_port))
        
        if self.state == self._CONNECTED:
            self.log(f"Disconnecting from <{self.remote_username}@{self.remote_ip}:{self.remote_port}>")
            self.state = self._IDLE
            self.reset()
            if self.on_disconnect: self.on_disconnect()

    def _handle_res_ok(self, sip_res, ret_addr): 
        if not self.last_msg:
            self.log("No last message that this is responding to. Discarding")
            return

        # if received from an INVITE
        if self.last_msg.method == SipPacket.INVITE:
            if not sip_res.sdp_pkt:
                self.log("Response to invite: No SDP Info received. Discarding.")
                return
            
            # save remote rtp info
            self.remote_rtp_ip = ret_addr
            self.remote_rtp_port = sip_res.sdp_pkt.media_streams[0]["port"]
            self.rtp_codecs = sip_res.sdp_pkt.media_streams[0]["fmt"]

            # record remote ip, port, etc.
            self.remote_ip          = sip_res.dest_ip
            self.remote_port        = int(sip_res.dest_port)
            self.remote_username    = sip_res.dest_username
            self.remote_tag         = sip_res.dest_tag
            self.call_id            = sip_res.call_id

            # send an ack message
            sip_ack = SipPacket()
            sip_ack.init(
                # mirror these from the invite
                method          = SipPacket.ACK,
                call_id         = self.call_id,
                cseq            = self.curr_cseq,
                src_ip          = self.local_ip,
                src_port        = self.local_port,
                dest_ip         = self.remote_ip,
                dest_port       = self.remote_port,
                src_username    = self.local_username,
                dest_username   = self.remote_username,
                src_tag         = self.local_tag,
                dest_tag        = self.remote_tag,
            )

            self.sock.sendto(sip_ack.encode(), (self.remote_ip, self.remote_port))
            self.last_msg = sip_ack
            self.curr_cseq += 1
            self.state = self._CONNECTED
            self.log(f'Successfully connected to <{self.remote_username}@{self.remote_ip}:{self.remote_port}>')
            if self.on_connect: self.on_connect()

        # TODO: THIS 
        if self.last_msg.method == SipPacket.BYE and self.state == self._CONNECTED:
            self.log(f"<{self.remote_username}@{self.remote_ip}:{self.remote_port}> is Disconnecting...")
            self.state = self._IDLE
            self.reset()
            if self.on_disconnect: self.on_disconnect()

    def _handle_res_busy(self, sip_res, ret_addr): 
        self.log("Dead code kekw")
        return
    def _handle_res_err(self, sip_res, ret_addr):
        self.log("Dead code kekw")
        return

    def find_port_pair(self, start_range=40000, end_range=60000):
        """ Finds an available pair of consecutive even and odd ports that can be used for RTP and RTCP. Returns only the first port in this pair as it is implied that they are consecutive. """
        for port in range(start_range, end_range, 2):
            try:
                rtpsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                rtcpsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                rtpsock.bind(('', port))
                rtcpsock.bind(('', port + 1))
                rtpsock.close()
                rtcpsock.close()

                return port
            except:
                continue
        return None




if __name__ == "__main__": 
    sess_a = SessionHandler('127.0.0.1', 5000, 'sess_a')
    sess_b = SessionHandler('127.0.0.1', 6000, 'sess_b')

    sess_a.open()
    sess_b.open()

    time.sleep(1)
    sess_a.connect_to('127.0.0.1', 6000, 'sess_b')
    
    time.sleep(0.5)
    print("sess_a", sess_a.local_rtp_port, sess_a.remote_rtp_port, sess_a.rtp_codecs)
    print("sess_b", sess_b.local_rtp_port, sess_b.remote_rtp_port, sess_b.rtp_codecs)

    time.sleep(0.5)
    sess_b.send_disconnect()
    
    time.sleep(4)
    print("sess_a", sess_a.local_rtp_port, sess_a.remote_rtp_port, sess_a.rtp_codecs)
    print("sess_b", sess_b.local_rtp_port, sess_b.remote_rtp_port, sess_b.rtp_codecs)




# if __name__ == "__main__":
#     sdp_packet_a = SdpPacket()
#     sdp_packet_a.init('notgian', '127.0.0.1', session_name='notgian session', rtpport=7200)
#
#     sdp_packet_a = SdpPacket()
#     sdp_packet_a.init('notgian', '127.0.0.1', session_name='notgian session', rtpport=7300)
#
#     cid = '123456789'
#
#     src_port = 5000
#     dst_port = 6000
#
#     print('\n\n'+'INVITE ================','\n\n')
#
#     sip_packet1 = SipPacket()
#     sip_packet1.init(method=SipPacket.INVITE,
#                      call_id=cid, 
#                      cseq=1,
#                      src_ip='127.0.0.1',
#                      src_port=src_port,
#                      dest_ip='127.0.0.1',
#                      dest_port=dst_port,
#                      src_username='bob',
#                      dest_username='alice',
#                      src_tag='tag-a@bob',
#                      sdp_pkt=sdp_packet_a)
#
#     print(sip_packet1.getAsText())
#     sip_packet2 = SipPacket()
#     sip_packet2.decode(sip_packet1.encode())
#     print('\n\n' + sip_packet2.getAsText())
#
#     print('\n\n'+'200 OK ================','\n\n')
#     sip_packet1 = SipPacket()
#     sip_packet1.init(method=SipPacket.INVITE,
#                      call_id=cid, 
#                      cseq=1,
#                      src_ip='127.0.0.1',
#                      src_port=src_port,
#                      dest_ip='127.0.0.1',
#                      dest_port=dst_port,
#                      src_username='bob',
#                      dest_username='alice',
#                      src_tag='tag-a@bob',
#                      sdp_pkt=sdp_packet_a,
#                      response=SipPacket.OK200,
#                      dest_tag='tag-b@alice')
#
#     print(sip_packet1.getAsText())
#     sip_packet2 = SipPacket()
#     sip_packet2.decode(sip_packet1.encode())
#     print('\n\n' + sip_packet2.getAsText())
#
#     print('\n\n'+'ACK ================','\n\n')
#     sip_packet1 = SipPacket()
#     sip_packet1.init(method=SipPacket.ACK,
#                      call_id=cid, 
#                      cseq=1,
#                      src_ip='127.0.0.1',
#                      src_port=src_port,
#                      dest_ip='127.0.0.1',
#                      dest_port=dst_port,
#                      src_username='bob',
#                      dest_username='alice',
#                      src_tag='tag-a@bob',
#                      dest_tag='tag-b@alice')
#
#     print(sip_packet1.getAsText())
#     sip_packet2 = SipPacket()
#     sip_packet2.decode(sip_packet1.encode())
#     print('\n\n' + sip_packet2.getAsText())
#
#     print('\n\n'+'BYE ================','\n\n')
#     sip_packet1 = SipPacket()
#     sip_packet1.init(method=SipPacket.BYE,
#                      call_id=cid, 
#                      cseq=1,
#                      src_ip='127.0.0.1',
#                      src_port=dst_port,
#                      dest_ip='127.0.0.1',
#                      dest_port=src_port,
#                      dest_username='bob',
#                      src_username='alice',
#                      dest_tag='tag-a@bob',
#                      src_tag='tag-b@alice')
#
#     print(sip_packet1.getAsText())
#     sip_packet2 = SipPacket()
#     sip_packet2.decode(sip_packet1.encode())
#     print('\n\n' + sip_packet2.getAsText())
#
#     print('\n\n'+'200 OK ================','\n\n')
#     sip_packet1 = SipPacket()
#     sip_packet1.init(method=SipPacket.BYE,
#                      call_id=cid, 
#                      cseq=1,
#                      src_ip='127.0.0.1',
#                      src_port=dst_port,
#                      dest_ip='127.0.0.1',
#                      dest_port=src_port,
#                      dest_username='bob',
#                      src_username='alice',
#                      dest_tag='tag-a@bob',
#                      src_tag='tag-b@alice')
#
#     print(sip_packet1.getAsText())
#     sip_packet2 = SipPacket()
#     sip_packet2.decode(sip_packet1.encode())
#     print('\n\n' + sip_packet2.getAsText())
