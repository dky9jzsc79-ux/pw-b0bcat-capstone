#!/usr/bin/env python3

import csv
import queue
import threading

import numpy as np

import read_tlv_terminal as rtt


class _DummySerial:
    def write(self, _data):
        return None

    def close(self):
        return None


def test_log_to_csv_writes_full_schema_and_frame_ids(tmp_path):
    rtt.initCsvLogging(output_dir=str(tmp_path))
    try:
        rtt.logToCsv(
            None,
            1,
            [1.111],
            [2.222],
            [3.333],
            [0.444],
            [4.555],
            [5.666],
            [6.777],
            [101],
            [202],
        )
        rtt.logToCsv(
            None,
            1,
            [7.111],
            [8.222],
            [9.333],
            [0.555],
            [10.555],
            [11.666],
            [12.777],
            [303],
            [404],
        )
    finally:
        csv_path = rtt.csv_filename
        rtt.saveCsvLog()

    with open(csv_path, newline='') as handle:
        rows = list(csv.reader(handle))

    assert rows[0] == [
        'Timestamp', 'Frame', 'ObjIdx', 'X(m)', 'Y(m)', 'Z(m)', 'V(m/s)',
        'Range(m)', 'Azimuth(deg)', 'Elevation(deg)', 'SNR', 'Noise'
    ]
    assert rows[1][1] == '0'
    assert rows[2][1] == '1'
    assert rows[1][10] == '101'
    assert rows[1][11] == '202'
    assert rows[2][10] == '303'
    assert rows[2][11] == '404'
    assert len(rows[1]) == len(rows[0])
    assert len(rows[2]) == len(rows[0])


def test_uart_frame_producer_enables_logging_without_csv_dir(monkeypatch):
    calls = {}

    def fake_serial_config(_config_file, cli_port, data_port):
        calls['ports'] = (cli_port, data_port)
        return _DummySerial(), _DummySerial()

    def fake_parse_config(_config_file):
        return {}

    def fake_init_csv_logging(output_dir=None):
        calls['output_dir'] = output_dir
        return True

    def fake_read_and_parse(_dataport, _config):
        return 1, {
            'xyz': np.array([[1.0, 2.0, 3.0]], dtype=np.float32),
            'v': [0.1],
            'snr': [42],
        }

    def fake_xyz_to_pointcloud(xyz, velocity=None, snr=None):
        calls['pointcloud'] = (xyz.tolist(), velocity, snr)
        return {'xyz': xyz.tolist()}

    def fake_save_csv_log():
        calls['saved'] = True

    monkeypatch.setattr(rtt, 'serialConfig', fake_serial_config)
    monkeypatch.setattr(rtt, 'parseConfigFile', fake_parse_config)
    monkeypatch.setattr(rtt, 'initCsvLogging', fake_init_csv_logging)
    monkeypatch.setattr(rtt, 'readAndParseData', fake_read_and_parse)
    monkeypatch.setattr(rtt, 'xyz_to_pointcloud', fake_xyz_to_pointcloud)
    monkeypatch.setattr(rtt, 'saveCsvLog', fake_save_csv_log)

    producer = rtt.UartFrameProducer(
        config_file='dummy.cfg',
        enable_logging=True,
        csv_dir=None,
    )

    data_queue = queue.Queue()
    producer.run_threaded(data_queue, max_frames=1, stop_event=threading.Event())

    assert calls['output_dir'] is None
    assert calls['saved'] is True
    assert data_queue.get(timeout=0.1) == {'xyz': [[1.0, 2.0, 3.0]]}