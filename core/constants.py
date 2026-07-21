# core/constants.py

ADC_VREF = 3.3
ADC_BITS = 12
ADC_MAX_VAL = 2 ** ADC_BITS
ADC_SIGNED = True  # Firmware centers raw counts by subtracting 2048, sending signed 16-bit values (-2048 to 2047)
