# 4.4 Discussion of Final Output Results

## 4.4.1 Overview of the Final Output

The final output of the Simple Chat Application is intended to provide a centralized, multi-client communication system based on TCP socket connections. The application uses a graphical user interface developed with Python Tkinter and supports communication between multiple connected clients through a central server.

The system is designed to support broadcast and unicast messaging while applying role-based access control. Its performance evaluation focuses on message delivery, latency, and throughput under different test conditions.

## 4.4.2 Performance Evaluation Criteria

The performance evaluation is planned around three primary metrics:

- **Message Delivery Success Rate:** Measures the percentage of expected message deliveries that are successfully received by their intended recipients.
- **Latency:** Measures the elapsed time between sending a message and its reception by the intended client. The measurement method and clock assumptions will be documented to ensure that the results are interpreted correctly.
- **Throughput:** Measures the number of successful message deliveries per second during a defined test period. For broadcast communication, each successful recipient delivery is counted separately.

These metrics will be used to evaluate the communication performance of the application under different workloads.

## 4.4.3 Benchmark Test Conditions

The benchmark tests will be conducted after the required integration and functional testing stages have been completed. Different test scenarios will be used to examine the effects of client count, message volume, and message payload size on application performance.

Each scenario will be repeated to improve measurement consistency. The test environment, Python version, operating system, number of connected clients, payload size, and execution duration will be recorded.

The raw measurements and calculated results will be stored in the project's `docs/test-evidence/` directory.

## 4.4.4 Discussion of Performance Results

The measured latency, throughput, and message delivery success rate will be analyzed to identify how the application behaves under different communication workloads.

The analysis will consider whether increasing the number of connected clients or the message payload size affects message delivery performance. Broadcast and unicast communication will also be evaluated separately where the test scenarios allow a meaningful comparison.

**Note:** Actual benchmark results have not yet been included in this preliminary draft. This section will be updated after the integration requirements are completed and the benchmark tests are executed. No numerical performance conclusions are made at this stage.

## 4.4.5 Limitations

The performance results will represent the specific test environment and workload used during evaluation. They should not be interpreted as universal network performance measurements.

Latency measurements will be interpreted according to the timing method used. Measurements based on a shared clock will be distinguished from measurements requiring synchronized clocks across different machines.

The evaluation will also consider the limitations of the available hardware, network environment, and number of test clients.