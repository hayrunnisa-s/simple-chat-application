# Chapter 4 — Section 4.1.3 and Chapter 8 contributions

**Member 3 · Server implementation**

Section 4.1.3 is ready for review by Member 8. The Chapter 8 paragraphs are for Member 2 to integrate into the group report.

### 4.1.3 Server-Side Implementation and Connection Lifecycle

The central server managed each connection in two stages. It first accepted a TCP socket and assigned a unique connection identifier. It then admitted the client to the active registry only after successful authentication. This separation allowed the server to close pending connections during shutdown without exposing them to other users in the meantime.

**Connection handling.** By default, `ChatServer` in `server/server.py` listened on the loopback address `127.0.0.1` at port `5000`. The accept loop started a worker thread for each connection [8], [9]. Each worker ran a `ClientHandler` from `server/client_handler.py` and maintained its own receive buffer. The handler used `FrameBuffer.feed_raw()` to assemble complete records and `decode_line()` to process each record separately. If a read contained malformed JSON followed by a valid request, the handler reported the error and still processed the valid request.

**Authentication and registration.** On receipt of a valid `join` request, the handler called `verify_credentials()` to check the password against the account’s salted SHA-256 digest. The server obtained the role from the account record. Incorrect credentials produced an `AUTH_FAILED` response and closed the connection. A client that attempted to send a message or remove another user before registration received `NOT_REGISTERED`.

After authentication, the server sent `welcome` with the assigned identifier, account name and role. It then registered the connection and sent a `user_list` that included the new client, followed by a `joined` notification. The server held the new connection’s send lock throughout this sequence so that a concurrent chat message could not arrive ahead of the initial user list. A separate thread processed membership updates in first-in, first-out order [10].

**Message delivery and access control.** The server copied the active connection identifiers, names and roles under the registry lock. It released the lock before calling the router described in Section 4.1.6 or writing to a socket. The router selected recipients, and the server sent each message under the recipient’s own send lock. Administrators and managers could send broadcast and private messages. Viewers could receive messages. Only administrators could issue a `kick` command. A prohibited operation produced `FORBIDDEN` and left the connection open.

**Disconnection and shutdown.** For a valid `kick`, the server notified the selected client, closed its socket and sent the remaining clients a departure notice and an updated list. If a read and a write both detected the same disconnection, the server removed the registry entry only once. A failed write to one recipient did not interrupt delivery to the others. During shutdown, the server stopped accepting connections, closed pending and registered sockets, and waited for the worker and publisher threads to exit.

**Verification.** All 13 server tests in `tests/test_server.py` passed on Linux with Python 3.12.16 using the loopback interface [13]. In one test, six simultaneous connections using the same account received distinct identifiers and the same final membership list. In another, the test injected a `BrokenPipeError` for one recipient during a broadcast. The server removed that connection, and the other recipient still received the message. The [server test log](../test-evidence/TC-01_TC-02_TC-06_server.log) recorded both the server tests and the 62 passing tests in the project suite at the time of [PR #24](https://github.com/hayrunnisa-s/simple-chat-application/pull/24).

---

## Chapter 8 contributions from Member 3

### 8.1 Conclusion

The server enforced account permissions throughout each session and kept simultaneous connections distinct, even when they used the same account. The broadcast test showed that a failed send to one recipient did not prevent delivery to another.

### 8.2 Limitations and Future Research Works

The prototype verified passwords against salted hashes, but it transmitted credentials and messages over TCP without encryption. A future version could use TLS with server certificate verification. The six-connection test established that the clients received a consistent user list under the tested conditions. Further experiments could measure delivery latency and memory use as the number of concurrent connections increased.
