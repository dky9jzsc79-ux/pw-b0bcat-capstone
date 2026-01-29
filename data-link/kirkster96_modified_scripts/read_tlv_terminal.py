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
#    - profile_2026_01_24T01_43_13_860.cfg (radar configuration file)
#    You can change the configuration file by updating the configFileName variable in the script.
#
# 4. Check your serial port names:
#    $ ls /dev/ttyACM*
#    Update CLIport and Dataport in serialConfig() if needed.
#
# 5. Run the script:
#    $ python3 read_tlv_terminal.py
#
# 6. To stop the script:
#    Press Ctrl+C
#
# ****************************************************************************

import serial
import time
import numpy as np
from parser_mmw_demo import parser_one_mmw_demo_output_packet

# Change the configuration file name
configFileName = 'profile_2026_01_24T01_43_13_860.cfg'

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
                        "noise": detectedNoise_array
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

def main():
    # Configure the serial port
    CLIport, Dataport = serialConfig(configFileName)

    # Get the configuration parameters from the configuration file
    configParameters = parseConfigFile(configFileName)
    
    print("\n" + "="*80)
    print("IWR6843 Radar - TLV Terminal Reader")
    print("Press Ctrl+C to stop")
    print("="*80)

    try:
        while True:
            # Read and parse the data
            dataOK, detObj = readAndParseData(Dataport, configParameters)
            
            # Small delay to avoid overwhelming the CPU
            time.sleep(0.03)  # ~30ms delay between reads
            
    except KeyboardInterrupt:
        print("\n\nStopping sensor...")
        CLIport.write(('sensorStop\n').encode())
        CLIport.close()
        Dataport.close()
        print("Sensor stopped and ports closed.")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--stop':
        stopSensor()
    else:
        main()