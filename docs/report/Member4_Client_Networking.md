### 4.1.X Client Networking Module (Member 4)

#### 4.1.X.1 Overview

The client networking module is responsible for establishing and maintaining the TCP connection between the client application and the server. It provides the communication layer required for clients to join the chat application, send messages, receive server responses, and disconnect safely.

The module was implemented in `client/network.py` and follows the shared communication protocol defined by the project. By using the common protocol functions, the networking layer avoids implementing message framing and JSON serialization independently. This ensures consistency between the client and server components.

#### 4.1.X.2 Connection Establishment and Lifecycle

The networking module provides connection management functionality through its `connect()`, `disconnect()`, and `reconnect()` methods.

During connection establishment, the module validates the supplied host and port values and prepares the join message before attempting to open a socket. The TCP connection is created using a connection timeout of five seconds. After a successful connection, the socket is configured with a one-second timeout to allow the receiving process to periodically check its termination signal.

Once the connection is established, the client starts a dedicated daemon thread for receiving incoming data and sends the join request to the server. Connection-related status events are placed in a thread-safe event queue so that the GUI layer can process them separately.

The `disconnect()` method performs a best-effort attempt to notify the server, signals the receiving thread to stop, closes the socket, and waits for the receiving thread to terminate. It also clears connection-specific client information, including the client ID and role.

The `reconnect()` method provides a convenient way to establish a new connection by first closing the existing connection and then initiating a new connection.

#### 4.1.X.3 Sending and Receiving Messages

Outgoing messages are constructed using the shared protocol module. The networking layer supports chat message transmission and the sending of kick requests through the corresponding message-building functions.

Incoming TCP data is processed incrementally because TCP does not preserve application-level message boundaries. The module uses the shared framing functionality to extract complete messages from received data before decoding them.

Decoded messages are then placed in the event queue for processing by the application layer. When a welcome message is received, the module updates the client's connection information, including the assigned client ID, username, and role.

This design separates network communication from the graphical user interface and provides a structured way to transfer server responses and connection-status events to the GUI.

#### 4.1.X.4 Error Handling and Reliability

Error handling was included to improve the reliability of client-server communication. The module validates connection parameters before creating a socket and handles connection failures, socket timeouts, and communication errors.

Protocol-related errors are handled according to their type. Recoverable message errors are reported through local error events without unnecessarily terminating an otherwise valid connection. Oversized frames are treated as connection-level errors and cause the connection to be closed.

A separate stop event is maintained for each connection. This prevents an older receiving thread from interfering with a newer connection after reconnection. Socket identity checks are also used to ensure that a receiving thread only performs cleanup for the socket it was created to handle.

The module additionally clears connection-specific state during disconnection, reducing the risk of stale client information being retained between connections.

#### 4.1.X.5 Threading and GUI Communication

The networking module uses a dedicated background receiving thread so that incoming server data can be processed independently of the main application flow.

A thread-safe queue is used to pass received messages, connection status updates, and local error notifications to the GUI layer. This approach provides a clear separation between network operations and interface updates.

The GUI is expected to consume these queued events from its main thread. Since connection establishment and disconnection may involve waiting for socket operations, these operations should be coordinated with the GUI through background execution during integration to prevent the interface from becoming unresponsive.

#### 4.1.X.6 Testing and Verification

The client networking module was tested independently to verify its main communication and connection-management responsibilities. The recorded tests covered connection handling, message transmission, receiving behavior, disconnection, reconnection-related state management, and protocol error handling.

The network-specific test run completed successfully with **8 tests passing**. A broader project test run also completed successfully with **49 tests passing** at the time it was executed.

These results provide evidence that the networking module's tested functionality works as expected in isolation and within the project test suite. Full end-to-end verification with the completed graphical interface should be confirmed during the final integration stage.

#### 4.1.X.7 Conclusion

The client networking module provides the communication foundation for the Simple Chat Application. It implements TCP connection management, message transmission and reception, background receiving, event-queue communication, and error handling.

By relying on the shared protocol module and separating network operations from GUI event processing, the implementation supports a modular architecture and provides a basis for integrating the client interface with the server-side communication system.
