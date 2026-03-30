## SIP Connection Logic

Bob                     Alice
Invite -->                        > Includes the info of Bob's rtp streams
                                    Bob records his rtp stream info
                                    Alice records Bob's rtp stream info
                   <-- 200 OK     > Includes the info of Alices's rtp streams
                                    Bob records Alice's rtp stream info 
                                    Alice records her rtp stream info
ACK    -->                        > Still includes the standard SIP headers
                                    Connection is established
                                    Bob records Alice's port, ip, username
                                    Alice records Bob's port, ip, username
