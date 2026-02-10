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
#    $ pip install pyserial numpy openpyxl
#
# 3. Ensure the following files are in the same directory:
#    - read_tlv_terminal.py (this file)
#    - parser_mmw_demo.py (TLV parser module)
#    - profile_2026_01_24T01_43_13_860.cfg (radar configuration file)
#    You can change the configuration file by updating the configFileName variable in the script.
#
# 4. Check your serial port names:
#    $ ls /dev/ttyUSB*
#    Update CLIport and Dataport in serialConfig() if needed.
#
# 5. Run the script:
#    $ python3 read_tlv_terminal.py              # Basic mode - print detected objects
#    $ python3 read_tlv_terminal.py --log        # Log all data to XLS file
#    $ python3 read_tlv_terminal.py --stream     # Raw byte stream, no parsing (hex)
#    $ python3 read_tlv_terminal.py --stop       # Stop sensor without reading
#    $ python3 read_tlv_terminal.py --help       # Show help message
#
# 6. To stop the script:
#    Press Ctrl+C
#
# ****************************************************************************

import serial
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

try:
    from openpyxl import Workbook
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

# Change the configuration file name
configFileName = 'profile_2026_01_24T01_43_13_860.cfg'

# Global logging state
xls_workbook = None
xls_worksheet = None
xls_filename = None
xls_row = 2  # Start after header row

# Constants
maxBufferSize = 2**15
byteBuffer = np.zeros(2**15, dtype='uint8')
byteBufferLength = 0
magicWord = [2, 1, 4, 3, 6, 5, 8, 7]
word = [1, 2**8, 2**16, 2**24]

def serialConfig(configFileName):
    """Configure the serial ports and send the config to the radar"""
    
    # Raspberry Pi with CP2105 (Silicon Labs Dual UART Bridge)
    CLIport = serial.Serial('/dev/ttyUSB0', 115200)
    Dataport = serial.Serial('/dev/ttyUSB1', 921600)
    
    # Windows - comment out if using Raspberry Pi
    # CLIport = serial.Serial('COM6', 115200)
    # Dataport = serial.Serial('COM5', 921600)

    # Read the configuration file and send it to the board
    config = [line.rstrip('\r\n') for line in open(configFileName)]
    for i in config:
        CLIport.write((i + '\n').encode())
        print(i)
        time.sleep(0.01)
        
    return CLIport, Dataport

def stopSensor():
    """Stop the sensor without starting a read loop.
    
    Usage: python read_tlv_terminal.py --stop
    """
    try:
        CLIport = serial.Serial('/dev/ttyUSB0', 115200)
        CLIport.write(('sensorStop\n').encode())
        time.sleep(0.1)
        CLIport.close()
        print("Sensor stopped.")
    except serial.SerialException as e:
        print(f"Error stopping sensor: {e}")


def initXlsLogging():
    """Initialize XLS file for logging detected objects.
    
    Usage: python read_tlv_terminal.py --log
    """
    global xls_workbook, xls_worksheet, xls_filename, xls_row
    
    if not OPENPYXL_AVAILABLE:
        print("Error: openpyxl not installed. Run: pip install openpyxl")
        return False
    
    xls_filename = f"radar_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    xls_workbook = Workbook()
    xls_worksheet = xls_workbook.active
    xls_worksheet.title = "Radar Data"
    
    # Write header row
    headers = ['Timestamp', 'Frame', 'ObjIdx', 'X(m)', 'Y(m)', 'Z(m)', 'V(m/s)', 
               'Range(m)', 'Azimuth(deg)', 'Elevation(deg)', 'SNR', 'Noise']
    for col, header in enumerate(headers, 1):
        xls_worksheet.cell(row=1, column=col, value=header)
    
    xls_row = 2
    print(f"Logging to: {xls_filename}")
    return True

def logToXls(frameNum, numDetObj, detectedX_array, detectedY_array, detectedZ_array,
             detectedV_array, detectedRange_array, detectedAzimuth_array,
             detectedElevation_array, detectedSNR_array, detectedNoise_array):
    """Log detected objects to XLS file."""
    global xls_row
    
    if xls_worksheet is None:
        return
    
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
    
    for i in range(numDetObj):
        xls_worksheet.cell(row=xls_row, column=1, value=timestamp)
        xls_worksheet.cell(row=xls_row, column=2, value=frameNum)
        xls_worksheet.cell(row=xls_row, column=3, value=i)
        xls_worksheet.cell(row=xls_row, column=4, value=round(detectedX_array[i], 3))
        xls_worksheet.cell(row=xls_row, column=5, value=round(detectedY_array[i], 3))
        xls_worksheet.cell(row=xls_row, column=6, value=round(detectedZ_array[i], 3))
        xls_worksheet.cell(row=xls_row, column=7, value=round(detectedV_array[i], 3))
        xls_worksheet.cell(row=xls_row, column=8, value=round(detectedRange_array[i], 3))
        xls_worksheet.cell(row=xls_row, column=9, value=round(detectedAzimuth_array[i], 2))
        xls_worksheet.cell(row=xls_row, column=10, value=round(detectedElevation_array[i], 2))
        xls_worksheet.cell(row=xls_row, column=11, value=int(detectedSNR_array[i]))
        xls_worksheet.cell(row=xls_row, column=12, value=int(detectedNoise_array[i]))
        xls_row += 1

def to_xyz_array(x, y, z):
    """Return an (N,3) float32 array from x/y/z lists."""
    if len(x) == 0:
        return np.empty((0, 3), dtype=np.float32)
    return np.column_stack((x, y, z)).astype(np.float32, copy=False)

def xyz_to_pointcloud(xyz: np.ndarray):
    """Convert (N,3) array to Open3D PointCloud."""
    if not OPEN3D_AVAILABLE:
        raise RuntimeError("open3d not installed. Run: pip install open3d")
    pcd = o3d.geometry.PointCloud()
    if xyz.size:
        # Open3D expects float64
        pcd.points = o3d.utility.Vector3dVector(xyz.astype(np.float64, copy=False))
    return pcd

class UartFrameProducer:
    """Drop-in replacement for FrameProducer using live UART data.

    Implements the same ``run_threaded`` interface as
    ``spatial-intelligence/pipeline/data_producer.FrameProducer`` so it can be
    used interchangeably in the pipeline runner (see ADR-016).
    """

    def __init__(self, config_file: str, cli_port: str = '/dev/ttyUSB0',
                 data_port: str = '/dev/ttyUSB1'):
        self.config_file = config_file
        self.cli_port = cli_port
        self.data_port = data_port
        self.running = False

    def run_threaded(self, data_queue, max_frames=None, stop_event=None,
                     pause_event=None):
        """Match FrameProducer.run_threaded signature."""
        CLIport = None
        Dataport = None
        try:
            CLIport, Dataport = serialConfig(self.config_file)
        except Exception as e:
            raise RuntimeError(
                f"UartFrameProducer: failed to open serial ports "
                f"(config={self.config_file}): {e}"
            ) from e
        configParameters = parseConfigFile(self.config_file)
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
                    pcd = xyz_to_pointcloud(detObj["xyz"])
                    try:
                        data_queue.put(pcd, timeout=0.01)
                        frames_produced += 1
                    except Full:
                        pass  # Queue full, LIFO will keep newest
        finally:
            if CLIport is not None:
                CLIport.write(('sensorStop\n').encode())
                CLIport.close()
            if Dataport is not None:
                Dataport.close()

    def stop(self):
        """Stop the producer (for threaded mode)."""
        self.running = False


def saveXlsLog():
    """Save and close the XLS log file."""
    global xls_workbook, xls_filename
    
    if xls_workbook is not None:
        xls_workbook.save(xls_filename)
        print(f"Data saved to: {xls_filename}")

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
    
    config = [line.rstrip('\r\n') for line in open(configFileName)]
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
            framePeriodicity = int(splitWords[5])
            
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
                    print(f"{'Obj':<5} {'X(m)':<10} {'Y(m)':<10} {'Z(m)':<10} {'V(m/s)':<10} {'Range(m)':<10} {'Azimuth(°)':<12} {'Elev(°)':<10} {'SNR':<8} {'Noise':<8}")
                    print("-"*80)
                    
                    for i in range(numDetObj):
                        print(f"{i:<5} {detectedX_array[i]:<10.3f} {detectedY_array[i]:<10.3f} {detectedZ_array[i]:<10.3f} {detectedV_array[i]:<10.3f} {detectedRange_array[i]:<10.3f} {detectedAzimuth_array[i]:<12.2f} {detectedElevation_array[i]:<10.2f} {detectedSNR_array[i]:<8} {detectedNoise_array[i]:<8}")
                    
                    # Log to XLS if enabled
                    logToXls(subFrameNumber, numDetObj, detectedX_array, detectedY_array,
                             detectedZ_array, detectedV_array, detectedRange_array,
                             detectedAzimuth_array, detectedElevation_array,
                             detectedSNR_array, detectedNoise_array)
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

def main(enable_logging=False, data_queue=None):
    # Initialize XLS logging if requested
    if enable_logging:
        if not initXlsLogging():
            return
    
    # Configure the serial port
    CLIport, Dataport = serialConfig(configFileName)

    # Get the configuration parameters from the configuration file
    configParameters = parseConfigFile(configFileName)
    
    print("\n" + "="*80)
    print("IWR6843 Radar - TLV Terminal Reader")
    if enable_logging:
        print(f"Logging to XLS: ENABLED")
    print("Press Ctrl+C to stop")
    print("="*80)

    try:
        while True:
            # Read and parse the data
            dataOK, detObj = readAndParseData(Dataport, configParameters)

            if dataOK and data_queue is not None:
                try:
                    pcd = xyz_to_pointcloud(detObj["xyz"])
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
        saveXlsLog()
        print("Sensor stopped and ports closed.")

if __name__ == "__main__":
    import sys
    
    if '--help' in sys.argv or '-h' in sys.argv:
        print("Usage: python read_tlv_terminal.py [OPTIONS]")
        print("")
        print("Options:")
        print("  --stop    Stop the sensor without reading data")
        print("  --log     Log all data to an XLS file (requires openpyxl)")
        print("  --stream  Raw byte stream with NO parsing (continuous hex output)")
        print("  --help    Show this help message")
        sys.exit(0)
    
    if '--stop' in sys.argv:
        stopSensor()
    elif '--stream' in sys.argv:
        # Raw stream mode - no TLV parsing, just dump bytes
        CLIport, Dataport = serialConfig(configFileName)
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
        enable_logging = '--log' in sys.argv
        main(enable_logging=enable_logging)
