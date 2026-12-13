
import csv
import getpass
import platform
import socket
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

# Projenin ana klasörünü Python modül arama yoluna ekle.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from common.protocol import (
    build_join,
    build_chat_message,
    encode_message,
    decode_line,
)


HOST = "127.0.0.1"
PORT = 5000

MESSAGE_COUNT = 100
REPEAT_COUNT = 3
CLIENT_COUNT = 3

RECIPIENTS = ["manager1", "manager2"]
WAIT_TIMEOUT = 15


def connect_client(username, password):
    """Connect and authenticate one client."""

    sock = socket.create_connection((HOST, PORT), timeout=5)
    stream = sock.makefile("rb")

    try:
        join_message = build_join(username, password)
        sock.sendall(encode_message(join_message))

        welcome_line = stream.readline()

        if not welcome_line:
            raise ConnectionError(
                f"{username}: Sunucudan yanıt alınamadı."
            )

        welcome = decode_line(welcome_line)

        if welcome.get("type") != "welcome":
            raise ConnectionError(
                f"{username}: Giriş başarısız. Yanıt: {welcome}"
            )

        client_id = welcome.get("client_id")

        if not client_id:
            raise ConnectionError(
                f"{username}: client_id alınamadı."
            )

        sock.settimeout(None)

        print(f"[OK] {username} bağlandı. ID: {client_id}")

        return {
            "username": username,
            "socket": sock,
            "stream": stream,
            "client_id": client_id,
        }

    except Exception:
        stream.close()
        sock.close()
        raise


def receiver_loop(
    client,
    received,
    send_times,
    condition,
    stop_event,
):
    """Receive messages and record reception timestamps."""

    username = client["username"]
    stream = client["stream"]

    while not stop_event.is_set():
        try:
            line = stream.readline()

            if not line:
                break

            event = decode_line(line)

            if event.get("type") != "message":
                continue

            message_id = event.get("message_id")

            if not message_id:
                continue

            receive_time = time.monotonic_ns()
            key = (message_id, username)

            with condition:
                if (
                    key not in received
                    and message_id in send_times
                ):
                    received[key] = receive_time
                    condition.notify_all()

        except (OSError, ValueError, ConnectionError):
            break


def close_clients(clients, stop_event, threads):
    """Stop receiver threads and close client connections."""

    stop_event.set()

    for client in clients:
        try:
            client["socket"].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    for client in clients:
        try:
            client["stream"].close()
        except OSError:
            pass

        try:
            client["socket"].close()
        except OSError:
            pass

    for thread in threads:
        thread.join(timeout=2)


def run_benchmark(run_number, passwords):
    """Run one benchmark repetition."""

    clients = []
    threads = []

    stop_event = threading.Event()
    condition = threading.Condition()

    received = {}
    send_times = {}
    message_ids = {}

    try:
        print(
            f"\n========== TEKRAR "
            f"{run_number}/{REPEAT_COUNT} =========="
        )

        admin = connect_client(
            "admin",
            passwords["admin"],
        )
        clients.append(admin)

        manager1 = connect_client(
            "manager1",
            passwords["manager1"],
        )
        clients.append(manager1)

        manager2 = connect_client(
            "manager2",
            passwords["manager2"],
        )
        clients.append(manager2)

        recipient_clients = {
            "manager1": manager1,
            "manager2": manager2,
        }

        # Start one receiver thread for each recipient.
        for username, client in recipient_clients.items():
            thread = threading.Thread(
                target=receiver_loop,
                args=(
                    client,
                    received,
                    send_times,
                    condition,
                    stop_event,
                ),
                daemon=True,
            )

            thread.start()
            threads.append(thread)

        print("\nÜç istemci bağlandı.")
        print("Broadcast testi başlıyor...")

        expected_deliveries = (
            MESSAGE_COUNT * len(RECIPIENTS)
        )

        send_errors = 0
        first_send_time = None

        # Send 100 broadcast messages.
        for number in range(1, MESSAGE_COUNT + 1):

            message_id = (
                f"run{run_number}-{number}-"
                f"{uuid.uuid4().hex}"
            )

            message_text = (
                f"BENCHMARK-RUN-{run_number}-"
                f"MESSAGE-{number}"
            )

            payload = build_chat_message(
                message_text,
                sender_id=admin["client_id"],
                sender_name="admin",
                recipient_id=None,
                message_id=message_id,
            )

            encoded_payload = encode_message(payload)

            send_time = time.monotonic_ns()

            if first_send_time is None:
                first_send_time = send_time

            send_times[message_id] = send_time
            message_ids[number] = message_id

            try:
                admin["socket"].sendall(encoded_payload)

            except OSError as error:
                send_errors += 1
                print(
                    f"[HATA] Mesaj {number} gönderilemedi: "
                    f"{error}"
                )

        print(
            f"{MESSAGE_COUNT} mesaj gönderildi."
        )
        print("Alıcıların mesajları alması bekleniyor...")

        # Wait for all expected recipient deliveries
        # or until the timeout is reached.
        deadline = time.monotonic() + WAIT_TIMEOUT

        with condition:
            while len(received) < expected_deliveries:

                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    break

                condition.wait(timeout=remaining)

        end_time = time.monotonic_ns()

        successful_deliveries = len(received)

        if first_send_time is not None:
            duration_seconds = (
                end_time - first_send_time
            ) / 1_000_000_000
        else:
            duration_seconds = 0

        if duration_seconds > 0:
            throughput = (
                successful_deliveries / duration_seconds
            )
        else:
            throughput = 0

        success_rate = (
            successful_deliveries
            / expected_deliveries
            * 100
        )

        print("\n----- TEKRAR SONUÇLARI -----")
        print(f"Beklenen teslimat: {expected_deliveries}")
        print(f"Başarılı teslimat: {successful_deliveries}")
        print(f"Başarı oranı: %{success_rate:.2f}")
        print(
            f"Throughput: {throughput:.2f} "
            "teslimat/saniye"
        )
        print(f"Süre: {duration_seconds:.4f} saniye")
        print(f"Gönderim hatası: {send_errors}")

        # Prepare one CSV row for every expected delivery.
        rows = []

        for number in range(1, MESSAGE_COUNT + 1):

            message_id = message_ids[number]
            send_time = send_times[message_id]

            message_text = (
                f"BENCHMARK-RUN-{run_number}-"
                f"MESSAGE-{number}"
            )

            payload_size = len(
                message_text.encode("utf-8")
            )

            for username in RECIPIENTS:

                receive_time = received.get(
                    (message_id, username)
                )

                if receive_time is not None:
                    latency_ms = (
                        receive_time - send_time
                    ) / 1_000_000
                    delivered = True
                else:
                    latency_ms = ""
                    delivered = False

                rows.append({
                    "run": run_number,
                    "message_number": number,
                    "recipient": username,
                    "delivered": delivered,
                    "latency_ms": latency_ms,
                    "payload_bytes": payload_size,
                    "client_count": CLIENT_COUNT,
                    "host": HOST,
                    "port": PORT,
                    "messages_sent": MESSAGE_COUNT,
                    "expected_deliveries": expected_deliveries,
                    "successful_deliveries": successful_deliveries,
                    "delivery_success_percent": success_rate,
                    "throughput_deliveries_per_second": throughput,
                    "duration_seconds": duration_seconds,
                    "send_errors": send_errors,
                    "os": platform.platform(),
                    "python_version": platform.python_version(),
                })

        return rows

    finally:
        close_clients(clients, stop_event, threads)


def main():

    print("========================================")
    print(" CHAT APPLICATION PERFORMANCE BENCHMARK")
    print("========================================")

    print(f"Sunucu: {HOST}:{PORT}")
    print(f"İstemci sayısı: {CLIENT_COUNT}")
    print(f"Broadcast mesajı: {MESSAGE_COUNT}")
    print(f"Tekrar sayısı: {REPEAT_COUNT}")
    print(f"Alıcı sayısı: {len(RECIPIENTS)}")

    print("\nŞifreleri girmen gerekiyor.")
    print("Şifre yazarken karakterlerin görünmemesi normaldir.\n")

    passwords = {
        "admin": getpass.getpass("admin şifresi: "),
        "manager1": getpass.getpass("manager1 şifresi: "),
        "manager2": getpass.getpass("manager2 şifresi: "),
    }

    all_rows = []

    for run_number in range(
        1,
        REPEAT_COUNT + 1,
    ):

        rows = run_benchmark(
            run_number,
            passwords,
        )

        all_rows.extend(rows)

    output_folder = (
        PROJECT_ROOT / "docs" / "test-evidence"
    )

    output_folder.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_file = (
        output_folder
        / f"benchmark_raw_{timestamp}.csv"
    )

    if all_rows:

        with output_file.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=all_rows[0].keys(),
            )

            writer.writeheader()
            writer.writerows(all_rows)

    print("\n========================================")
    print("BENCHMARK TESTİ TAMAMLANDI")
    print("========================================")

    print(f"Toplam ham kayıt: {len(all_rows)}")
    print(f"CSV dosyası: {output_file}")

    print(
        "\nNot: Sonuçlar gerçek test ölçümleridir. "
        "Eksik teslimatlar da CSV dosyasına kaydedilir."
    )


if __name__ == "__main__":
    main()
