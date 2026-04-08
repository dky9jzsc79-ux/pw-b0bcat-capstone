# ****************************************************************************
# Simplified IWR6843 TLV Reader - Terminal Output Only (No PyQt)
# 
# Based on code from: https://github.com/kirkster96/IWR6843-Read-Data-Python-MMWAVE-SDK
# Modified to remove PyQt dependencies and output TLV data to terminal.
#
# ****************************************************************************
# HOW TO RUN THIS FILE:
# ****************************************************************************
#
# 1. Prerequisites:
#    - Raspberry Pi with Python 3 installed
#    - IWR6843 radar sensor connected via USB
#    - Required Python packages installed
#
# 2. Install dependencies:
#    $ pip install pyserial numpy
#
# 3. Ensure the following files are in the same directory:
#    - read_tlv_terminal.py (this file)
#    - parser_mmw_demo.py (TLV parser module)
#
#    The radar configuration file lives under DSP_cfg/ at the repo root
#    (default: DSP_cfg/profile_2026_01_24T01_43_13_860.cfg). You can change
#    the configuration file using the --config argument.
#
# 4. Check your serial port names:
#    $ ls /dev/ttyUSB*
#    Update CLIport and Dataport in serialConfig() if needed.
#
# 5. Run the script:
#    $ python3 read_tlv_terminal.py              # Basic mode - print detected objects
#    $ python3 read_tlv_terminal.py --config myconfig.cfg  # Use a specific config file
#    $ python3 read_tlv_terminal.py --log        # Log all data to CSV file
#    $ python3 read_tlv_terminal.py --log --commit  # Log to CSV and auto-commit to git
#    $ python3 read_tlv_terminal.py --stream     # Raw byte stream, no parsing (hex)
#    $ python3 read_tlv_terminal.py --stop       # Stop sensor without reading
#    $ python3 read_tlv_terminal.py --help       # Show help message
#
# 6. To stop the script:
#    Press Ctrl+C

# ****************************************************************************

import argparse
import csv
import os
import serial
import subprocess
import time
import numpy as np
from datetime import datetime
from parser_mmw_demo import parser_one_mmw_demo_output_packet
from queue import Full

try:
    import open3d as o3d
    OPEN3D_AVAILABLE = True
except ImportError:
    OPEN3D_AVAILABLE = False

# Default configuration file name
DEFAULT_CONFIG_FILE = os.path.join('DSP_cfg', 'xwr68xx_profile_2026_03_03T16_40_40_382_high_resolution.cfg')

# Global logging state
csv_file = None
csv_writer = None
csv_filename = None
csv_frame_counter = 0

# Constants
maxBufferSize = 2**15
byteBuffer = np.zeros(2**15, dtype='uint8')
byteBufferLength = 0
magicWord = [2, 1, 4, 3, 6, 5, 8, 7]
word = [1, 2**8, 2**16, 2**24]

SCRIPT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

def resolve_config_path(config_file):
    """Resolve config path relative to repo root (for DSP_cfg)."""
    if os.path.isabs(config_file):
        return config_file
    root_path = os.path.join(SCRIPT_ROOT, config_file)
    if os.path.exists(root_path):
        return root_path
    return os.path.join(SCRIPT_ROOT, 'DSP_cfg', config_file)

def serialConfig(configFileName, cli_port='/dev/ttyACM0', data_port='/dev/ttyACM1'):
    """Configure the serial ports and send the config to the radar"""
    
    CLIport = serial.Serial(cli_port, 115200)
    Dataport = serial.Serial(data_port, 921600)

    # Read the configuration file and send it to the board
    config_path = resolve_config_path(configFileName)
    config = [line.rstrip('\r\n') for line in open(config_path)]
    for i in config:
        CLIport.write((i + '\n').encode())
        print(i)
        time.sleep(0.01)
        
    return CLIport, Dataport

def stopSensor(cli_port='/dev/ttyACM0'):
    """Stop the sensor without starting a read loop.
    
    Args:
        cli_port: CLI serial port (default: /dev/ttyACM0 for Raspberry Pi).

    Usage: python read_tlv_terminal.py --stop
           python read_tlv_terminal.py --stop --cli-port COM6
    """
    try:
        CLIport = serial.Serial(cli_port, 115200)
        CLIport.write(('sensorStop\n').encode())
        time.sleep(0.1)
        CLIport.close()
        print("Sensor stopped.")
    except serial.SerialException as e:
        print(f"Error stopping sensor: {e}")


def initCsvLogging(output_dir=None):
    """Initialize CSV file for logging detected objects.

    Args:
        output_dir: Directory to save the CSV file.  Defaults to the current
                    working directory.  The directory is created if it does not
                    already exist.

    Usage:
        python read_tlv_terminal.py --log
        python read_tlv_terminal.py --log --csv-dir ./radar_data
    """
    global csv_file, csv_writer, csv_filename, csv_frame_counter

    target_dir = output_dir or os.getcwd()
    os.makedirs(target_dir, exist_ok=True)

    basename = f"radar_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    csv_filename = os.path.join(target_dir, basename)
    csv_file = open(csv_filename, 'w', newline='')
    csv_writer = csv.writer(csv_file)
    csv_frame_counter = 0

    # Write header row
    headers = ['Timestamp', 'Frame', 'ObjIdx', 'X(m)', 'Y(m)', 'Z(m)', 'V(m/s)', 
               'Range(m)', 'Azimuth(deg)', 'Elevation(deg)', 'SNR', 'Noise']
    csv_writer.writerow(headers)

    print(f"Logging to: {csv_filename}")
    return True

def logToCsv(frameNum, numDetObj, detectedX_array, detectedY_array, detectedZ_array,
             detectedV_array, detectedRange_array, detectedAzimuth_array,
             detectedElevation_array, detectedSNR_array=None,
             detectedNoise_array=None
             ):
    """Log detected objects to CSV file."""
    global csv_frame_counter

    if csv_writer is None:
        return
    
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
    frame_id = csv_frame_counter if frameNum is None else frameNum
    
    for i in range(numDetObj):
        snr_value = ''
        noise_value = ''
        if detectedSNR_array is not None and i < len(detectedSNR_array):
            snr_value = int(detectedSNR_array[i])
        if detectedNoise_array is not None and i < len(detectedNoise_array):
            noise_value = int(detectedNoise_array[i])

        row = [
            timestamp,
            frame_id,
            i,
            round(detectedX_array[i], 3),
            round(detectedY_array[i], 3),
            round(detectedZ_array[i], 3),
            round(detectedV_array[i], 3),
            round(detectedRange_array[i], 3),
            round(detectedAzimuth_array[i], 2),
            round(detectedElevation_array[i], 2),
            snr_value,
            noise_value,
        ]
        csv_writer.writerow(row)

    csv_frame_counter += 1

def to_xyz_array(x, y, z):
    """Return an (N,3) float32 array from x/y/z lists."""
    if len(x) == 0:
        return np.empty((0, 3), dtype=np.float32)
    return np.column_stack((x, y, z)).astype(np.float32, copy=False)

def pack_velocity_snr_as_rgb(velocity, snr, num_points):
    """Pack metadata into RGB channels as float64 values: R=velocity, B=snr."""
    rgb = np.zeros((num_points, 3), dtype=np.float64)
    if num_points == 0:
        return rgb

    velocity_arr = np.asarray(velocity if velocity is not None else [], dtype=np.float64).reshape(-1)
    snr_arr = np.asarray(snr if snr is not None else [], dtype=np.float64).reshape(-1)

    vel_count = min(num_points, velocity_arr.size)
    snr_count = min(num_points, snr_arr.size)
    if vel_count:
        rgb[:vel_count, 0] = velocity_arr[:vel_count]
    if snr_count:
        rgb[:snr_count, 2] = snr_arr[:snr_count]

    return rgb

def xyz_to_pointcloud(xyz: np.ndarray, velocity=None, snr=None):
    """Convert XYZ to Open3D PointCloud and encode metadata in RGB channels."""
    if not OPEN3D_AVAILABLE:
        raise RuntimeError("open3d not installed. Run: pip install open3d")
    pcd = o3d.geometry.PointCloud()
    num_points = xyz.shape[0] if xyz.ndim == 2 else 0
    if xyz.size:
        # Open3D expects float64
        pcd.points = o3d.utility.Vector3dVector(xyz.astype(np.float64, copy=False))
    pcd.colors = o3d.utility.Vector3dVector(pack_velocity_snr_as_rgb(velocity, snr, num_points))
    return pcd

class UartFrameProducer:
    """Drop-in replacement for FrameProducer using live UART data.

    Implements the same ``run_threaded`` interface as
    ``spatial-intelligence/pipeline/data_producer.FrameProducer`` so it can be
    used interchangeably in the pipeline runner (see ADR-016).
    """

    def __init__(self, config_file: str, cli_port: str = '/dev/ttyACM0',
                 data_port: str = '/dev/ttyACM1', csv_dir: str = None,
                 enable_logging: bool = False):
        self.config_file = config_file
        self.cli_port = cli_port
        self.data_port = data_port
        self.enable_logging = enable_logging
        self.csv_dir = csv_dir
        self.running = False

    def run_threaded(self, data_queue, max_frames=None, stop_event=None,
                     pause_event=None):
        """Match FrameProducer.run_threaded signature."""
        CLIport = None
        Dataport = None
        try:
            CLIport, Dataport = serialConfig(self.config_file,
                                             cli_port=self.cli_port,
                                             data_port=self.data_port)
        except Exception as e:
            raise RuntimeError(
                f"UartFrameProducer: failed to open serial ports "
                f"(config={self.config_file}): {e}"
            ) from e
        configParameters = parseConfigFile(self.config_file)
        if self.enable_logging:
            initCsvLogging(output_dir=self.csv_dir)
        self.running = True
        frames_produced = 0

        try:
            while self.running:
                if stop_event and stop_event.is_set():
                    break
                if pause_event and pause_event.is_set():
                    time.sleep(0.1)
                    continue
                if max_frames is not None and frames_produced >= max_frames:
                    break

                dataOK, detObj = readAndParseData(Dataport, configParameters)
                if dataOK:
                    pcd = xyz_to_pointcloud(detObj["xyz"], detObj.get("v"), detObj.get("snr"))
                    try:
                        data_queue.put(pcd, timeout=0.01)
                        frames_produced += 1
                    except Full:
                        pass  # Queue full, LIFO will keep newest
                time.sleep(0.03)  # Allow serial buffer to accumulate data
        finally:
            if CLIport is not None:
                CLIport.write(('sensorStop\n').encode())
                CLIport.close()
            if Dataport is not None:
                Dataport.close()
            if self.enable_logging:
                saveCsvLog()

    def stop(self):
        """Stop the producer (for threaded mode)."""
        self.running = False


def saveCsvLog():
    """Save and close the CSV log file."""
    global csv_file, csv_writer, csv_filename
    
    if csv_file is not None:
        csv_file.close()
        csv_file = None
        csv_writer = None
        print(f"Data saved to: {csv_filename}")

def commitCsvLog():
    """Commit the CSV log file to git."""
    global csv_filename
    
    if csv_filename is None:
        return
    
    try:
        # Add the CSV file to git
        subprocess.run(['git', 'add', csv_filename], check=True)
        
        # Commit with a descriptive message
        commit_msg = f"Add radar log: {csv_filename}"
        subprocess.run(['git', 'commit', '-m', commit_msg], check=True)
        
        print(f"Committed to git: {csv_filename}")
    except subprocess.CalledProcessError as e:
        print(f"Git commit failed: {e}")
    except FileNotFoundError:
        print("Git not found. Skipping commit.")

def streamRawBytes(Dataport):
    """Stream raw bytes from serial port with no parsing.
    
    Usage: python read_tlv_terminal.py --stream
    """
    print("\n" + "="*80)
    print("RAW BYTE STREAM (no parsing) - Press Ctrl+C to stop")
    print("="*80)
    
    try:
        while True:
            if Dataport.in_waiting > 0:
                data = Dataport.read(Dataport.in_waiting)
                # Print as continuous hex stream
                hex_str = ' '.join(f'{b:02X}' for b in data)
                print(hex_str, end=' ', flush=True)
    except KeyboardInterrupt:
        print("\n\nStream stopped.")

def parseConfigFile(configFileName):
    """Parse the configuration file to get radar parameters"""
    configParameters = {}
    
    config_path = resolve_config_path(configFileName)
    config = [line.rstrip('\r\n') for line in open(config_path)]
    for i in config:
        splitWords = i.split(" ")
        
        numRxAnt = 4
        numTxAnt = 3
        
        if "profileCfg" in splitWords[0]:
            startFreq = int(float(splitWords[2]))
            idleTime = int(splitWords[3])
            rampEndTime = float(splitWords[5])
            freqSlopeConst = float(splitWords[8])
            numAdcSamples = int(splitWords[10])
            numAdcSamplesRoundTo2 = 1
            
            while numAdcSamples > numAdcSamplesRoundTo2:
                numAdcSamplesRoundTo2 = numAdcSamplesRoundTo2 * 2
                
            digOutSampleRate = int(splitWords[11])
            
        elif "frameCfg" in splitWords[0]:
            chirpStartIdx = int(splitWords[1])
            chirpEndIdx = int(splitWords[2])
            numLoops = int(splitWords[3])
            numFrames = int(splitWords[4])
            framePeriodicity = int(float(splitWords[5]))
            
    numChirpsPerFrame = (chirpEndIdx - chirpStartIdx + 1) * numLoops
    configParameters["numDopplerBins"] = numChirpsPerFrame / numTxAnt
    configParameters["numRangeBins"] = numAdcSamplesRoundTo2
    configParameters["rangeResolutionMeters"] = (3e8 * digOutSampleRate * 1e3) / (2 * freqSlopeConst * 1e12 * numAdcSamples)
    configParameters["rangeIdxToMeters"] = (3e8 * digOutSampleRate * 1e3) / (2 * freqSlopeConst * 1e12 * configParameters["numRangeBins"])
    configParameters["dopplerResolutionMps"] = 3e8 / (2 * startFreq * 1e9 * (idleTime + rampEndTime) * 1e-6 * configParameters["numDopplerBins"] * numTxAnt)
    configParameters["maxRange"] = (300 * 0.9 * digOutSampleRate) / (2 * freqSlopeConst * 1e3)
    configParameters["maxVelocity"] = 3e8 / (4 * startFreq * 1e9 * (idleTime + rampEndTime) * 1e-6 * numTxAnt)
    
    return configParameters

def readAndParseData(Dataport, configParameters):
    """Read and parse the TLV data from the radar"""
    global byteBuffer, byteBufferLength

    dataOK = 0
    detObj = {}

    readBuffer = Dataport.read(Dataport.in_waiting)
    byteVec = np.frombuffer(readBuffer, dtype='uint8')
    byteCount = len(byteVec)

    # Check that the buffer is not full, and then add the data to the buffer
    if (byteBufferLength + byteCount) < maxBufferSize:
        byteBuffer[byteBufferLength:byteBufferLength + byteCount] = byteVec[:byteCount]
        byteBufferLength = byteBufferLength + byteCount
    
    # Check that the buffer has some data
    if byteBufferLength > 16:
        
        # Check for all possible locations of the magic word
        possibleLocs = np.where(byteBuffer == magicWord[0])[0]

        # Confirm that is the beginning of the magic word and store the index in startIdx
        startIdx = []
        for loc in possibleLocs:
            check = byteBuffer[loc:loc+8]
            if np.all(check == magicWord):
                startIdx.append(loc)

        # Check that startIdx is not empty
        if startIdx:
            
            # Remove the data before the first start index
            if startIdx[0] > 0 and startIdx[0] < byteBufferLength:
                byteBuffer[:byteBufferLength-startIdx[0]] = byteBuffer[startIdx[0]:byteBufferLength]
                byteBuffer[byteBufferLength-startIdx[0]:] = np.zeros(len(byteBuffer[byteBufferLength-startIdx[0]:]), dtype='uint8')
                byteBufferLength = byteBufferLength - startIdx[0]
                
            # Check that there have no errors with the byte buffer length
            if byteBufferLength < 0:
                byteBufferLength = 0

            # Read the total packet length
            totalPacketLen = np.matmul(byteBuffer[12:12+4], word)
            
            # Check that all the packet has been read
            if (byteBufferLength >= totalPacketLen) and (byteBufferLength != 0):
                
                # Parse the packet
                parser_result, \
                headerStartIndex, \
                totalPacketNumBytes, \
                numDetObj, \
                numTlv, \
                subFrameNumber, \
                detectedX_array, \
                detectedY_array, \
                detectedZ_array, \
                detectedV_array, \
                detectedRange_array, \
                detectedAzimuth_array, \
                detectedElevation_array, \
                detectedSNR_array, \
                detectedNoise_array = parser_one_mmw_demo_output_packet(byteBuffer, byteBufferLength, False)

                if parser_result == 0:
                    xyz = to_xyz_array(detectedX_array, detectedY_array, detectedZ_array)
                    detObj = {
                        "numObj": numDetObj,
                        "x": detectedX_array,
                        "y": detectedY_array,
                        "z": detectedZ_array,
                        "v": detectedV_array,
                        "range": detectedRange_array,
                        "azimuth": detectedAzimuth_array,
                        "elevation": detectedElevation_array,
                        "snr": detectedSNR_array,
                        "noise": detectedNoise_array,
                        "xyz": xyz
                    }
                    dataOK = 1
                    
                    # Print the detected objects to terminal
                    print("\n" + "="*80)
                    print(f"Frame: numDetObj = {numDetObj}, numTlv = {numTlv}, subFrame = {subFrameNumber}")
                    print("-"*80)
                    print(f"{'Obj':<5} {'X(m)':<10} {'Y(m)':<10} {'Z(m)':<10} {'V(m/s)':<10} {'Range(m)':<10} {'Azimuth(°)':<12} {'Elev(°)':<10}" 
                          # + f" {'SNR':<8} {'Noise':<8}"  # Deprecated: TLV type 7 no longer produced
                          )
                    print("-"*80)
                    
                    for i in range(numDetObj):
                        print(f"{i:<5} {detectedX_array[i]:<10.3f} {detectedY_array[i]:<10.3f} {detectedZ_array[i]:<10.3f} {detectedV_array[i]:<10.3f} {detectedRange_array[i]:<10.3f} {detectedAzimuth_array[i]:<12.2f} {detectedElevation_array[i]:<10.2f}"
                              # + f" {detectedSNR_array[i]:<8} {detectedNoise_array[i]:<8}"  # Deprecated: TLV type 7 no longer produced
                              )
                    
                    # Log to CSV if enabled
                    logToCsv(None, numDetObj, detectedX_array, detectedY_array,
                             detectedZ_array, detectedV_array, detectedRange_array,
                             detectedAzimuth_array, detectedElevation_array,
                             detectedSNR_array, detectedNoise_array
                             )
                else:
                    print("Error parsing frame")

                # Shift the buffer
                shiftSize = totalPacketNumBytes
                byteBuffer[:byteBufferLength - shiftSize] = byteBuffer[shiftSize:byteBufferLength]
                byteBuffer[byteBufferLength - shiftSize:] = np.zeros(len(byteBuffer[byteBufferLength - shiftSize:]), dtype='uint8')
                byteBufferLength = byteBufferLength - shiftSize
                
                if byteBufferLength < 0:
                    byteBufferLength = 0

    return dataOK, detObj

def main(configFileName, enable_logging=False, auto_commit=False, data_queue=None,
         csv_dir=None, cli_port='/dev/ttyACM0', data_port='/dev/ttyACM1'):
    # Initialize CSV logging if requested
    if enable_logging:
        if not initCsvLogging(output_dir=csv_dir):
            return
    
    # Configure the serial port
    CLIport, Dataport = serialConfig(configFileName, cli_port=cli_port,
                                     data_port=data_port)

    # Get the configuration parameters from the configuration file
    configParameters = parseConfigFile(configFileName)
    
    print("\n" + "="*80)
    print("IWR6843 Radar - TLV Terminal Reader")
    if enable_logging:
        print(f"Logging to CSV: ENABLED")
        if auto_commit:
            print(f"Auto-commit to git: ENABLED")
    print("Press Ctrl+C to stop")
    print("="*80)

    try:
        while True:
            # Read and parse the data
            dataOK, detObj = readAndParseData(Dataport, configParameters)

            if dataOK and data_queue is not None:
                try:
                    pcd = xyz_to_pointcloud(detObj["xyz"], detObj.get("v"), detObj.get("snr"))
                    try:
                        data_queue.put(pcd, timeout=0.01)
                    except Full:
                        pass
                except RuntimeError as e:
                    print(f"Error: {e}")
                    data_queue = None
            
            # Small delay to avoid overwhelming the CPU
            time.sleep(0.03)  # ~30ms delay between reads
            
    except KeyboardInterrupt:
        print("\n\nStopping sensor...")
        CLIport.write(('sensorStop\n').encode())
        CLIport.close()
        Dataport.close()
        saveCsvLog()
        if auto_commit and enable_logging:
            commitCsvLog()
        print("Sensor stopped and ports closed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='IWR6843 TLV Terminal Reader - Read and parse radar data',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--config', '-c', type=str, default=DEFAULT_CONFIG_FILE,
                        help=f'Path to the radar configuration file (default: {DEFAULT_CONFIG_FILE})')
    parser.add_argument('--stop', action='store_true',
                        help='Stop the sensor without reading data')
    parser.add_argument('--log', action='store_true',
                        help='Log all data to a CSV file')
    parser.add_argument('--csv-dir', type=str, default=None,
                        help='Directory to save the CSV log file (default: current directory, requires --log)')
    parser.add_argument('--commit', action='store_true',
                        help='Auto-commit the CSV log file to git when stopping (requires --log)')
    parser.add_argument('--stream', action='store_true',
                        help='Raw byte stream with NO parsing (continuous hex output)')
    parser.add_argument('--cli-port', type=str, default='/dev/ttyACM0',
                        help='CLI serial port (default: /dev/ttyACM0 for Raspberry Pi, e.g. COM6 on Windows)')
    parser.add_argument('--data-port', type=str, default='/dev/ttyACM1',
                        help='Data serial port (default: /dev/ttyACM1 for Raspberry Pi, e.g. COM5 on Windows)')
    
    args = parser.parse_args()
    configFileName = args.config
    
    if args.stop:
        stopSensor(cli_port=args.cli_port)
    elif args.stream:
        # Raw stream mode - no TLV parsing, just dump bytes
        CLIport, Dataport = serialConfig(configFileName, cli_port=args.cli_port,
                                         data_port=args.data_port)
        try:
            streamRawBytes(Dataport)
        except KeyboardInterrupt:
            pass
        finally:
            CLIport.write(('sensorStop\n').encode())
            CLIport.close()
            Dataport.close()
            print("Sensor stopped and ports closed.")
    else:
        main(configFileName, enable_logging=args.log, auto_commit=args.commit,
             csv_dir=args.csv_dir, cli_port=args.cli_port,
             data_port=args.data_port)