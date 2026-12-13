# 4.4 Performance Benchmarking and Evaluation

## 4.4.1 Overview

This section presents the performance evaluation of the Simple Chat Application. The purpose of the benchmark was to measure the application's message delivery performance under a controlled local testing environment.

The evaluation focused on four main performance aspects:

- **Latency:** The elapsed time between sending a message and receiving it at the intended recipient.
- **Throughput:** The number of successful recipient deliveries per second.
- **Delivery Success Rate:** The percentage of expected recipient deliveries that were successfully received.
- **GUI Responsiveness:** The ability of the client interface to remain usable while messages are being sent and received.

A repeatable Python benchmark script was developed to automate the broadcast messaging scenario, collect measurements, and save the results in CSV format. Additional scripts were used to generate graphical representations of the collected performance data.

The benchmark was designed to evaluate the application's behavior under a small, controlled workload. Therefore, the results represent the tested configuration and should not be interpreted as a complete evaluation of large-scale network performance.

## 4.4.2 Performance Evaluation Metrics

Three quantitative metrics were used to evaluate the performance of the application. GUI responsiveness was evaluated separately through manual observation.

### A. Message Delivery Latency

Latency represents the elapsed time between the sender starting a message transmission and the intended recipient receiving and processing the corresponding message.

The benchmark used Python's `time.monotonic_ns()` function to record timestamps. The elapsed time was calculated in milliseconds.

The formula is:

**Latency (ms) = (Receive Time - Send Time) / 1,000,000**

The monotonic clock was selected because it measures elapsed time without being affected by changes to the system clock.

Since the benchmark was conducted on the same computer using the localhost environment, the measured value represents application-level send-to-receive elapsed time. It includes local processing and message handling. It should not be interpreted as pure network latency or Internet communication delay.

### B. Message Throughput

Throughput measures how many successful recipient deliveries the application can complete per second.

The formula is:

**Throughput = Successful Recipient Deliveries / Measurement Duration**

The unit used in this evaluation is recipient deliveries per second.

For broadcast communication, each intended recipient delivery is counted separately. Therefore, one broadcast message sent to two recipients represents two expected recipient deliveries.

### C. Delivery Success Rate

Delivery success rate measures the proportion of expected recipient deliveries that were successfully received.

The formula is:

**Delivery Success Rate (%) = (Successful Deliveries / Expected Deliveries) Ã— 100**

A delivery was considered successful when the corresponding message was received by its intended recipient and matched using its message identifier.

## 4.4.3 Benchmark Test Conditions and Methodology

The benchmark was conducted using three connected clients in a local environment.

The server was configured to listen on `127.0.0.1:5000`. One administrator client acted as the sender, while two manager clients acted as the intended recipients.

The benchmark scenario used broadcast messaging. The administrator sent 100 messages during each test run, and each message was expected to reach both manager clients.

The same scenario was repeated three times under the same general testing conditions.

### Benchmark Configuration

| Parameter | Configuration |
|---|---|
| Application | Simple Chat Application |
| Communication Protocol | TCP |
| Server Address | 127.0.0.1 |
| Server Port | 5000 |
| Testing Environment | Localhost |
| Operating System | Windows 11 (Build 26300) |
| Python Version | 3.13.15 |
| Total Connected Clients | 3 |
| Sender | Administrator |
| Recipients | manager1 and manager2 |
| Communication Type | Broadcast |
| Messages per Run | 100 |
| Number of Test Runs | 3 |
| Expected Deliveries per Message | 2 |
| Expected Deliveries per Run | 200 |
| Total Expected Deliveries | 600 |

The benchmark messages contained variable text payload sizes ranging from 25 to 27 bytes. The average message text size was 25.92 bytes. These values represent the UTF-8 encoded message text, not the complete JSON record transmitted over the TCP connection.

### Test Procedure

The following procedure was used during the performance evaluation:

1. The chat server was started on the localhost address.
2. Three clients connected to the server and authenticated using their assigned accounts.
3. The administrator client was selected as the message sender.
4. The two manager clients were selected as the expected broadcast recipients.
5. The benchmark script generated and sent 100 uniquely identified broadcast messages.
6. The receiving clients' message arrival times were recorded.
7. Each received message was matched with its corresponding message identifier.
8. Latency, throughput, and delivery success rate were calculated.
9. The same test scenario was repeated three times.
10. Raw measurements and calculated results were saved as CSV files for further analysis.

### Expected Delivery Calculation

Each broadcast message was expected to reach two recipients.

Expected deliveries per run:

**100 messages Ã— 2 recipients = 200 deliveries**

Total expected deliveries:

**200 deliveries Ã— 3 runs = 600 deliveries**

This calculation was used as the basis for evaluating the delivery success rate.

## 4.4.4 Discussion of Performance Results

The benchmark completed three test runs. A total of 600 recipient deliveries were expected, and all 600 deliveries were successfully received.

Therefore, the overall delivery success rate was 100% under the tested localhost conditions.

### Table 4.8. Performance Benchmark Results

| Metric | Run 1 | Run 2 | Run 3 |
|---|---:|---:|---:|
| Expected Deliveries | 200 | 200 | 200 |
| Successful Deliveries | 200 | 200 | 200 |
| Delivery Success Rate | 100% | 100% | 100% |
| Average Latency (ms) | 1.2532 | 0.1771 | 0.1830 |
| Minimum Latency (ms) | 0.3835 | 0.0513 | 0.0489 |
| Maximum Latency (ms) | 1.8575 | 0.4658 | 0.5870 |
| Throughput (deliveries/s) | 25,029.10 | 32,018.96 | 30,972.70 |
| Measurement Duration (s) | 0.0079907 | 0.0062463 | 0.0064573 |

### Overall Results

The following values summarize the results across all three test runs.

| Overall Metric | Result |
|---|---:|
| Total Expected Deliveries | 600 |
| Total Successful Deliveries | 600 |
| Overall Delivery Success Rate | 100% |
| Average Latency | 0.5378 ms |
| Minimum Latency | 0.0489 ms |
| Maximum Latency | 1.8575 ms |
| Average Throughput | 29,340.25 deliveries/s |

The overall average latency was calculated using all 600 recipient delivery measurements. The average throughput represents the arithmetic mean of the three individual run throughput values.

### A. Latency Analysis

The average latency values for the three test runs were 1.2532 ms, 0.1771 ms, and 0.1830 ms, respectively.

The first run recorded a higher average latency than the second and third runs. This difference may be associated with initial connection or system scheduling conditions. However, the available measurements do not establish a definitive cause.

The overall average latency across all 600 recipient deliveries was approximately 0.5378 milliseconds.

**Figure 4.4. Average Message Delivery Latency**

![Average Message Delivery Latency](../test-evidence/benchmark_latency.png)

The latency graph presents the average latency measured during each benchmark run. It allows comparison of the elapsed delivery times across the three repeated tests.

### B. Throughput Analysis

The measured throughput values were 25,029.10, 32,018.96, and 30,972.70 recipient deliveries per second.

The second test run achieved the highest measured throughput, while the first run recorded the lowest value.

The average throughput across the three runs was approximately 29,340.25 recipient deliveries per second.

**Figure 4.5. Message Delivery Throughput**

![Message Delivery Throughput](../test-evidence/benchmark_throughput.png)

The throughput graph compares the number of successful recipient deliveries per second across the three benchmark runs. Since broadcast messages were sent to two recipients, each successful recipient delivery was counted separately.

### C. Delivery Success Analysis

All three benchmark runs achieved a 100% delivery success rate.

Each run contained 200 expected recipient deliveries, and all 200 deliveries were successfully received. Across the three runs, the application successfully delivered all 600 expected recipient deliveries.

**Figure 4.6. Delivery Success Rate**

![Delivery Success Rate](../test-evidence/benchmark_success_rate.png)

The delivery success graph shows that the application achieved a 100% delivery success rate in each of the three test runs.

### D. GUI Responsiveness

During manual testing, the client application interfaces remained responsive while messages were being sent and received. No visible freezing or interruption was observed during the tested messaging scenario.

This observation indicates that the GUI remained usable during basic communication operations. However, this evaluation was based on manual observation rather than automated response-time measurements. Therefore, no numerical GUI responsiveness result is reported.

### Overall Performance Interpretation

The results demonstrate that the application successfully delivered all expected broadcast messages under the tested localhost configuration.

The measured latency and throughput values provide an initial indication of the application's performance under a small workload involving three connected clients. Manual testing also indicated that the client interfaces remained usable during basic messaging operations.

However, these measurements describe only the tested configuration. They should not be generalized to larger client groups, remote network environments, or substantially different message sizes.

## 4.4.5 Limitations and Future Improvements

Although the benchmark provided useful performance measurements, several limitations should be considered.

### A. Localhost Testing Environment

The benchmark was conducted on a single computer using the localhost address. Therefore, the measurements do not represent communication over a physical LAN, WAN, or the Internet.

The recorded latency represents application-level send-to-receive elapsed time measured with a monotonic clock. It should not be interpreted as pure network latency.

### B. Limited Number of Clients

The evaluation used three connected clients: one administrator sender and two manager recipients.

Larger client groups were not evaluated. Therefore, the results do not establish how the application would perform under substantially higher concurrent connection loads.

### C. Fixed Message Workload

The benchmark used 100 broadcast messages per run and repeated the scenario three times.

The message text sizes ranged from 25 to 27 bytes. Larger messages, different message formats, and other communication patterns were not evaluated in this experiment.

### D. Limited Communication Scenarios

The automated benchmark focused on broadcast messaging. Unicast communication was not included in the automated performance measurements.

Although unicast and broadcast functionality were checked separately during application testing, their performance was not compared in this benchmark.

### E. Hardware and Software Dependencies

Performance measurements may vary depending on the computer's hardware, operating system, Python runtime, background processes, and system workload.

The results should therefore be considered specific to the environment in which the tests were executed.

### F. GUI Responsiveness Evaluation

GUI responsiveness was evaluated through manual observation rather than a dedicated automated measurement. Consequently, the evaluation does not provide numerical GUI response times or detailed measurements of interface responsiveness under heavier workloads.

### Future Improvements

Future performance evaluations could include:

- Testing with a larger number of simultaneous clients.
- Comparing broadcast and unicast throughput and latency.
- Evaluating larger message payloads.
- Repeating the benchmark over a local area network.
- Increasing the number of benchmark repetitions.
- Evaluating performance under heavier workloads.
- Investigating performance changes as the number of connected clients increases.
- Performing automated GUI responsiveness tests under different messaging workloads.

These additional experiments would provide a more comprehensive understanding of the application's scalability and performance characteristics.

## 4.4.6 Summary

The performance evaluation measured message delivery latency, throughput, and delivery success rate using a repeatable Python benchmark script. GUI responsiveness was also examined through manual observation.

Three benchmark runs were conducted with three connected clients. Each run sent 100 broadcast messages from the administrator client to two manager recipients.

A total of 600 recipient deliveries were expected, and all 600 deliveries were successfully received. The overall delivery success rate was therefore 100%.

The average latency across all recipient deliveries was approximately 0.5378 milliseconds, while the average throughput across the three runs was approximately 29,340.25 recipient deliveries per second.

Manual testing indicated that the client interfaces remained responsive during the tested messaging scenario. However, GUI responsiveness was not measured using an automated timing method.

The results indicate that the application performed successfully under the tested localhost conditions. Nevertheless, further testing with more clients, different communication scenarios, larger payloads, and remote network environments would be necessary to evaluate its scalability.

The raw benchmark measurements, calculated summary results, test plan, data schema, and generated performance graphs are stored in the project's `docs/test-evidence/` directory for reference and reproducibility.
