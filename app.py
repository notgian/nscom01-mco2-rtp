import socket
from client import Client
from tkinter import Tk, mainloop, Button, Label, LabelFrame, font, Entry, filedialog
from tkinter.messagebox import showerror, showinfo, showwarning


class RtpApp:
    def __init__(self):
        self.root = Tk()

        # configs
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=1)
        # self.root.rowconfigure(0, weight=1)

        
        # fonts
        self.header_font = font.Font(family="Arial", size=18, weight="bold")
        self.body_font = font.Font(family="Arial", size=12)
        self.body_bold = font.Font(family="Arial", size=12, weight="bold")

        # building the gui 
        self._build_local_setup()
        self._build_remote_setup()
        self._build_conn_info()
        self._build_send_audio()

        self.client = None

    def _build_local_setup(self):
        self.local_header = LabelFrame(self.root, text="Local Client Setup", font=self.header_font)
        self.local_header.grid(padx=20, pady=20, column=0, row=0, sticky='we')

        self.local_ip_label = Label(self.local_header, text="ip4: ", font=self.body_font)
        self.local_ip_entry = Entry(self.local_header)
        self.local_ip_entry.insert(0, '127.0.0.1')
        self.local_ip_label.grid(sticky='w', padx=20, pady=5, column=0, row=0, columnspan=2)
        self.local_ip_entry.grid(sticky='w', padx=20, pady=5, column=2, row=0, columnspan=8)

        self.local_port_label = Label(self.local_header, text="port: ", font=self.body_font)
        self.local_port_entry = Entry(self.local_header)
        self.local_port_entry.insert(0, '4000')
        self.local_port_label.grid(sticky='w', padx=20, pady=5, column=0, row=1, columnspan=2)
        self.local_port_entry.grid(sticky='w', padx=20, pady=5, column=2, row=1, columnspan=8)

        self.local_user_label = Label(self.local_header, text="username: ", font=self.body_font)
        self.local_user_entry = Entry(self.local_header)
        self.local_user_entry.insert(0, 'Annonymous')
        self.local_user_label.grid(sticky='w', padx=20, pady=5, column=0, row=2, columnspan=2)
        self.local_user_entry.grid(sticky='w', padx=20, pady=5, column=2, row=2, columnspan=8)

        self.local_button = Button(self.local_header, text="Setup", command=self._create_client)
        self.local_button.grid(padx=20, pady=5, column=0, row=3, columnspan=10, sticky='we')

    def _build_remote_setup(self):
        self.remote_header = LabelFrame(self.root, text="Remote Client Connection", font=self.header_font)
        self.remote_header.grid(padx=20, pady=20, column=1, row=0, sticky='we')

        self.remote_ip_label = Label(self.remote_header, text="ip4: ", font=self.body_font)
        self.remote_ip_entry = Entry(self.remote_header)
        self.remote_ip_entry.insert(0, '127.0.0.1')
        self.remote_ip_label.grid(sticky='w', padx=20, pady=5, column=0, row=0, columnspan=2)
        self.remote_ip_entry.grid(sticky='w', padx=20, pady=5, column=2, row=0, columnspan=8)

        self.remote_port_label = Label(self.remote_header, text="port: ", font=self.body_font)

        self.remote_port_entry = Entry(self.remote_header)
        self.remote_port_entry.insert(0, '5000')
        self.remote_port_label.grid(sticky='w', padx=20, pady=5, column=0, row=1, columnspan=2)
        self.remote_port_entry.grid(sticky='w', padx=20, pady=5, column=2, row=1, columnspan=8)

        self.remote_user_label = Label(self.remote_header, text="username: ", font=self.body_font)
        self.remote_user_entry = Entry(self.remote_header)
        self.remote_user_entry.insert(0, 'Annonymous')
        self.remote_user_label.grid(sticky='w', padx=20, pady=5, column=0, row=2, columnspan=2)
        self.remote_user_entry.grid(sticky='w', padx=20, pady=5, column=2, row=2, columnspan=8)

        self.remote_button = Button(self.remote_header, text="Connect")
        self.remote_button.grid(padx=20, pady=5, column=0, row=3, columnspan=10, sticky='we')

    def _build_conn_info(self):
        # top-level labelframe
        self.connection_info = LabelFrame(self.root, text="Connection", font=self.header_font) 
        self.connection_info.grid(pady=20, padx=5, column=0, columnspan=2, row=1, sticky='we')
        
        # conn statuses
        self.status_frame = LabelFrame(self.connection_info, text="Session Status", font=self.body_bold)
        self.status_frame.grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky='we')
        # connected to
        self.connected_to_label = Label(self.status_frame, text="Connected to: ", font=self.body_font)
        self.connected_to_uri = Label(self.status_frame, text="username@127.0.0.1:4121", font=self.body_bold)
        self.connected_to_label.grid(row=0, column=0, padx=10, pady=5, sticky='w')
        self.connected_to_uri.grid(row=0, column=1, padx=10, pady=5, sticky='w')
        # play state
        self.playing_label = Label(self.status_frame, text="Playing audio:", font=self.body_font)
        self.playing_value = Label(self.status_frame, text="", font=self.body_bold)
        self.playing_label.grid(row=1, column=0, padx=10, pady=5, sticky='w')
        self.playing_value.grid(row=1, column=1, padx=10, pady=5, sticky='w')
        # send state
        self.sending_label = Label(self.status_frame, text="Sending audio:", font=self.body_font)
        self.sending_value = Label(self.status_frame, text="", font=self.body_bold)
        self.sending_label.grid(row=2, column=0, padx=10, pady=5, sticky='w')
        self.sending_value.grid(row=2, column=1, padx=10, pady=5, sticky='w')

        self.disconnect_button = Button(self.status_frame, text="Disconnect", font=self.body_bold)
        self.disconnect_button.grid(row=3, column=0, columnspan=2, padx=10, pady=5, sticky='we')

        self.connection_info.columnconfigure(0, weight=1)
        self.connection_info.columnconfigure(1, weight=1)
        # sender reports
        self.sr_frame = LabelFrame(self.connection_info, text="Last Sender Report Received", font=self.body_bold)
        self.sr_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        self.sr_frame.columnconfigure(1, weight=1)
        sr_fields = ["NTP Timestamp:", "RTP Timestamp:", "Packet Count:", "Octet Count:"]
        for i, text in enumerate(sr_fields):
            Label(self.sr_frame, text=text, font=self.body_font).grid(row=i, column=0, sticky="w", padx=5)
            Label(self.sr_frame, text="0", font=self.body_font, anchor="w").grid(row=i, column=1, sticky="we", padx=5)

        # receiver reports
        self.rr_frame = LabelFrame(self.connection_info, text="Last Receiver Report Received", font=self.body_bold)
        self.rr_frame.grid(row=1, column=1, padx=10, pady=10, sticky="nsew")
        self.rr_frame.columnconfigure(1, weight=1)
        rr_fields = ["Fraction Lost:", "Total Lost:", "Highest Seq:", "Interarrival Jitter:", "LSR:", "DLSR:"]
        for i, text in enumerate(rr_fields):
            Label(self.rr_frame, text=text, font=self.body_font).grid(row=i, column=0, sticky="w", padx=5)
            Label(self.rr_frame, text="0", font=self.body_font, anchor="w").grid(row=i, column=1, sticky="we", padx=5)

    def _build_send_audio(self):
        # top level frame
        self.file_frame = LabelFrame(self.root, text="Send Audio", font=self.header_font)
        self.file_frame.grid(padx=20, pady=10, column=0, row=2, columnspan=2, sticky='we')
        
        self.file_frame.columnconfigure(1, weight=1)
        self.file_label = Label(self.file_frame, text="Selected File:", font=self.body_font)
        self.file_label.grid(row=0, column=0, padx=10, pady=10, sticky='w')
        self.file_path_entry = Entry(self.file_frame, font=self.body_font)
        self.file_path_entry.grid(row=0, column=1, padx=10, pady=10, sticky='we')
        
        def browse_file():
            filename = filedialog.askopenfilename(
                initialdir=".",
                title="Select Audio File",
                filetypes=(("WAV files", "*.wav"), ("all files", "*.*"))
            )
            if filename:
                self.file_path_entry.delete(0, 'end')
                self.file_path_entry.insert(0, filename)

        self.browse_button = Button(self.file_frame, text="Browse", command=browse_file)
        self.browse_button.grid(row=0, column=2, padx=10, pady=10)

        self.send_button = Button(
            self.file_frame, 
            text="Send Audio", 
            font=self.body_bold, 
            bg="#e1e1e1"
        )

        self.stop_button = Button(
            self.file_frame, 
            text="Stop", 
            font=self.body_bold, 
            bg="#e1e1e1"
        )

        self.send_button.grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky='we')
        self.stop_button.grid(row=1, column=2, columnspan=1, padx=10, pady=10, sticky='we')

    def _create_client(self):
        if self.client is not None:
            showwarning("WARNING", "Client has already been initialized.")

        try:
            local_ip = self.local_ip_entry.get().strip()
            local_port = self.local_port_entry.get().strip()
            local_user = self.local_user_entry.get().strip()

            # Validate IP Address
            try:
                socket.inet_aton(local_ip)
            except socket.error:
                showerror("Input Error", f"'{local_ip}' is not a valid IPv4 address.")
                return

            # Validate port
            if not local_port.isdigit():
                showerror("Input Error", "Port must be a number.")
                return
            local_port = int(local_port)
            if not (1024 <= local_port <= 65535):
                showerror("Input Error", "Port must be between 1024 and 65535.")
                return

            if not local_user:
                showwarning("Input Warning", "Please enter a username.")
                return

            new_client = Client(myip=local_ip,
                                sip_port=local_port, 
                                username=local_user)

            new_client.session.open()
        except Exception as e:
            showerror("Error", f"Client could not be created! {e}")
            return

        showinfo("INFO", f"Client initialized successfully! {local_user}@{local_ip}:{local_port}")

if __name__ == "__main__":
    RtpApp()
    mainloop()
