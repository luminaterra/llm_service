#!/usr/bin/env python3
"""🖥️ llm_service Hardware Detection Module

    Automatic hardware detection and quantization recommendation engine.
    Detects CPU, NVIDIA GPU, and system RAM to provide optimal model
    quantization suggestions based on available resources.
    
    Supports:
    - NVIDIA GPU detection via nvidia-smi
    - System memory detection via /proc/meminfo (Linux) or WMI (Windows)
    - Automatic quantization level recommendations
    - Model size awareness and compatibility checking
"""

import subprocess
import platform
import logging
from typing import Dict, Any, Optional

# Configure logger
logger = logging.getLogger(__name__)


# ============================================================================
# 🖥️ Hardware Detection Functions
# ============================================================================

def detect_hardware() -> Dict[str, Any]:
    """🔍 Detect system hardware specifications.
    
    Automatically detects:
    - CPU information
    - NVIDIA GPU details (via nvidia-smi)
    - System RAM size
    
    Returns:
        Dict containing hardware specifications:
        - cpu: CPU model/identifier
        - gpu_nvidia: NVIDIA GPU model and driver version
        - gpu_intel: Intel GPU information (if applicable)
        - gpu_memory_gb: GPU memory in GB
        - ram_gb: System RAM in GB
        - quantization_recommendations: Dict of recommended quantization levels
    """
    hw_info = {
        "cpu": "Unknown",
        "gpu_nvidia": "Unknown",
        "gpu_intel": "Unknown",
        "gpu_memory_gb": 0,
        "ram_gb": 0,
        "quantization_recommendations": {},
    }
    
    try:
        # Detect NVIDIA GPU via nvidia-smi
        _detect_nvidia_gpu(hw_info)
    except Exception as e:
        logging.warning(f"NVIDIA GPU detection failed: {e}")
    
    try:
        # Detect system RAM
        _detect_system_ram(hw_info)
    except Exception as e:
        logging.warning(f"System RAM detection failed: {e}")
    
    # Generate quantization recommendations based on detected hardware
    _generate_quantization_recommendations(hw_info)
    
    return hw_info


def _detect_nvidia_gpu(hw_info: Dict[str, Any]) -> None:
    """🅰️ Detect NVIDIA GPU details using nvidia-smi.
    
    Queries nvidia-smi for GPU model, driver version, and memory size.
    Only works on systems with NVIDIA GPUs and the NVIDIA driver installed.
    
    Args:
        hw_info: Hardware info dict to populate
    """
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        
        if result.returncode == 0:
            lines = result.stdout.strip().split("\n")
            for line in lines:
                parts = line.split(", ")
                if len(parts) >= 2:
                    # Parse GPU name (may contain commas, take first two parts as name)
                    gpu_name = parts[0].strip()
                    driver_version = parts[1].strip() if len(parts) > 1 else "Unknown"
                    
                    # Parse GPU memory
                    mem_str = parts[2].strip() if len(parts) > 2 else "0"
                    try:
                        mem_mb = int(mem_str)
                        gpu_memory_gb = round(mem_mb / 1024, 1)
                    except (ValueError, IndexError):
                        gpu_memory_gb = 0
                    
                    hw_info.update(
                        {
                            "gpu_nvidia": gpu_name,
                            "driver_version": driver_version,
                            "gpu_memory_gb": gpu_memory_gb,
                        }
                    )
                    break  # Use first GPU found
    except FileNotFoundError:
        # nvidia-smi not available - no NVIDIA GPU
        pass
    except Exception as e:
        logging.warning(f"Error parsing nvidia-smi output: {e}")


def _detect_system_ram(hw_info: Dict[str, Any]) -> None:
    """💾 Detect system RAM size.
    
    Works on Linux (/proc/meminfo), macOS, and Windows.
    Falls back to estimated values if detection fails.
    
    Args:
        hw_info: Hardware info dict to populate
    """
    system = platform.system()
    
    try:
        if system == "Linux":
            with open("/proc/meminfo", "r") as f:
                meminfo = f.read()
            for line in meminfo.split("\n"):
                if "MemTotal:" in line:
                    mem_kb = int(line.split(":")[1].split()[0])
                    hw_info["ram_gb"] = round(mem_kb / 1024 / 1024, 1)
                    break
        elif system == "Darwin":  # macOS
            result = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                mem_bytes = int(result.stdout.strip())
                hw_info["ram_gb"] = round(mem_bytes / 1024 / 1024 / 1024, 1)
        elif system == "Windows":
            # Try Windows Management Interface
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                # Get native memory status
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_uint32),
                        ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullExtendedAvailablePageFile", ctypes.c_uint64),
                    ]
                
                os_ex = MEMORYSTATUSEX()
                os_ex.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if kernel32.GlobalMemoryStatusEx(ctypes.byref(os_ex)):
                    hw_info["ram_gb"] = round(os_ex.ullTotalPhys / 1024 / 1024 / 1024, 1)
            except ImportError:
                pass
        else:
            # Fallback: assume reasonable default
            hw_info["ram_gb"] = 16.0
    except Exception as e:
        logging.warning(f"RAM detection failed for {system}: {e}")
        hw_info["ram_gb"] = 8.0  # Safe default


# ============================================================================
# 🎯 Quantization Recommendations
# ============================================================================

def get_optimal_settings(hardware_info: Dict[str, Any]) -> Dict[str, Any]:
    """🎯 Get optimal settings based on detected hardware.
    
    Analyzes the detected hardware and provides quantization recommendations
    for LLM model deployment. Returns suggested quantization levels, context
    window sizes, and offloading configurations.
    
    Args:
        hardware_info: Hardware info dict from detect_hardware()
        
    Returns:
        Dict of optimal settings including:
        - primary_model: Recommended quantization for main model
        - reasoning_model: Recommended quantization for reasoning tasks
        - lightweight: Recommended quantization for lightweight usage
        - context_window: Suggested context window size in tokens
        - offload_layers: Suggested CPU offload layer count
    """
    gpu_memory = hardware_info.get("gpu_memory_gb", 0)
    ram_gb = hardware_info.get("ram_gb", 0)
    gpu_name = hardware_info.get("gpu_nvidia", "")
    
    settings = {
        "primary_model": "",
        "reasoning_model": "",
        "lightweight": "",
        "context_window": 32768,
        "offload_layers": 0,
    }
    
    # Determine recommendations based on GPU memory
    if gpu_memory >= 24:
        # High-end: 24GB+ can run large quantized models
        settings["primary_model"] = "Q4_K_M or Q5_K_M (full precision)"
        settings["reasoning_model"] = "Q4_K_M or unquantized"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 32768
        settings["offload_layers"] = 0
        
    elif gpu_memory >= 16:
        # Mid-high: 16GB can run well-quantized large models
        settings["primary_model"] = "Q4_K_M or Q5_K_M (full precision)"
        settings["reasoning_model"] = "Q4_K_M or unquantized"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 32768
        settings["offload_layers"] = 0
        
    elif gpu_memory >= 12:
        # Mid: 12GB can run Q4_K_M models with some offloading
        settings["primary_model"] = "Q4_K_M"
        settings["reasoning_model"] = "Q4_K_M + CPU offload (gpu-layers 10-20)"
        settings["lightweight"] = "Q5_K_M"
        settings["context_window"] = 16384
        settings["offload_layers"] = 5
        
    elif gpu_memory >= 8:
        # Minimum for decent performance: 8GB
        settings["primary_model"] = "Q3_K_M (best balance)"
        settings["reasoning_model"] = "Q3_K_M + CPU offload (gpu-layers 20-30)"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 8192
        settings["offload_layers"] = 20
        
    elif gpu_memory >= 6:
        # Lower-end 6GB: use heavier quantization
        settings["primary_model"] = "Q2_K or Q3"
        settings["reasoning_model"] = "Q4 or CPU offload"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 4096
        settings["offload_layers"] = 30
        
    elif gpu_memory >= 4:
        # Very low: 4GB GPU
        settings["primary_model"] = "Q2_K or Q3"
        settings["reasoning_model"] = "Q4 or CPU offload"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 2048
        settings["offload_layers"] = 35
        
    else:
        # No GPU: CPU only
        settings["primary_model"] = "CPU only (llama-cpp-python)"
        settings["reasoning_model"] = "CPU only"
        settings["lightweight"] = "Q4_K_M"
        settings["context_window"] = 512
        settings["offload_layers"] = 0
    
    # Adjust based on system RAM if available
    if ram_gb >= 32:
        # Large RAM: can extend context window
        if settings["context_window"] < 32768:
            settings["context_window"] = 32768
    elif ram_gb >= 16:
        # Moderate RAM
        if settings["context_window"] < 8192:
            settings["context_window"] = 8192
    elif ram_gb < 8:
        # Limited RAM: reduce context window further
        if settings["context_window"] > 4096:
            settings["context_window"] = 4096
    
    # Special handling for specific GPU models
    if "RTX" in str(gpu_name).upper() or "GTX" in str(gpu_name).upper():
        # NVIDIA GeForce cards - may have limitations on ECC/unlocked features
        if settings["primary_model"].startswith("Q"):
            # Ensure quantization is compatible
            pass  # Most modern quantizations work fine
    
    # Log the recommendations
    logging.info(f"硬件检测结果: {hardware_info}")
    logging.info(f"量化建议: {settings}")
    
    return settings


# ============================================================================
# 🔧 Export Public API
# ============================================================================

__all__ = [
    "detect_hardware",
    "get_optimal_settings",
]