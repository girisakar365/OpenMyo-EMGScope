#!/usr/bin/env python3
"""
tests/test_serial_read.py
Test script to read and verify serial output from the ESP32 firmware.
--port
--baud
--format
"""

import argparse
import sys
import os
import serial
import binascii

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.port_detect import find_best_port
from core.protocol import decode_packet, PACKET_SIZE, SYNC_BYTES, ChecksumError


def read_loop(port: str, baud: int, output_format: str):
    print(f"Opening {port} at {baud} baud. Output format: {output_format}. Press Ctrl+C to stop.")
    try:
        with serial.Serial(port, baud, timeout=1) as ser:
            ser.reset_input_buffer()
            while True:
                # Sync to 0xAA 0xAA
                sync0 = ser.read(1)
                if sync0 != SYNC_BYTES[:1]:
                    continue
                sync1 = ser.read(1)
                if sync1 != SYNC_BYTES[1:2]:
                    continue

                packet = sync0 + sync1 + ser.read(PACKET_SIZE - 2)
                if len(packet) != PACKET_SIZE:
                    continue
                
                if output_format == "binary":
                    print(binascii.hexlify(packet).decode("ascii"))
                elif output_format == "text":
                    try:
                        timestamp_us, channels = decode_packet(packet)
                        line = f"t={timestamp_us}us | " + ", ".join(f"CH{i + 1}={v}" for i, v in enumerate(channels))
                        print(line)
                    except ChecksumError:
                        print("Checksum error in packet!")
                    except ValueError as e:
                        print(f"Error decoding packet: {e}")
                        
    except serial.SerialException as exc:
        print(f"Serial error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nTest stopped.")

def main():
    parser = argparse.ArgumentParser(description="Test script to read serial data from the microcontroller.")
    parser.add_argument("--port", type=str, help="Serial port (default: auto-detect)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate")
    parser.add_argument("--format", type=str, choices=["text", "binary"], default="text", 
                        help="Output format: 'text' (decoded) or 'binary' (raw hex)")
    
    args = parser.parse_args()
    
    port = args.port or find_best_port()
    if not port:
        print("No compatible serial port found.", file=sys.stderr)
        sys.exit(1)
        
    read_loop(port, args.baud, args.format)

if __name__ == "__main__":
    main()
