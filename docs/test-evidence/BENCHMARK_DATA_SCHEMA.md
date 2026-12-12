
# Performance Benchmark Data Schema

## 1. Purpose

This document defines the data fields and calculation methods used to record and evaluate performance benchmark results.

## 2. Raw Data Fields

Each expected recipient delivery will be recorded as a separate row.

The raw benchmark data will include the following fields:

| Field | Description |
|---|---|
| run_id | Identifier of the benchmark execution |
| scenario_id | Identifier of the test scenario |
| message_id | Unique identifier of the message |
| route_type | Broadcast or unicast |
| sender_id | Server-assigned sender connection ID |
| recipient_id | Server-assigned recipient connection ID |
| payload_bytes | Message payload size in bytes |
| send_time_ns | Message sending timestamp |
| receive_time_ns | Message reception timestamp |
| latency_ms | Measured elapsed time in milliseconds |
| delivery_status | Success or failure |

## 3. Performance Calculations

### 3.1 Message Latency

Latency will be calculated using the difference between the sending and receiving timestamps.

Latency measurements will use a monotonic clock when timestamps are collected on the same computer.

### 3.2 Message Throughput

Message throughput will be calculated as:

Successful recipient deliveries / Measurement duration

The measurement unit will be deliveries per second.

### 3.3 Message Delivery Success Rate

Delivery success rate will be calculated as:

(Successful expected recipient deliveries / Total expected recipient deliveries) * 100

For broadcast messages, each intended recipient will count as a separate expected delivery.

## 4. Data Validation

The collected data will be checked for:

- Missing expected deliveries
- Duplicate deliveries
- Unexpected recipients
- Invalid or missing timestamps
- Inconsistent message identifiers

## 5. Repeated Measurements

Each benchmark scenario will be repeated under the same documented test conditions.

The results of individual runs will be retained so that consistency can be evaluated.

## 6. Reporting

Raw measurements and calculated summaries will be stored separately.

Tables and graphs in the final report will be generated from recorded test data.

No estimated or fabricated measurement values will be presented as actual results.

## 7. Measurement Limitations

The latency measurement method and its limitations will be documented.

If sender and receiver timestamps cannot be reliably compared, one-way end-to-end latency will not be claimed.
