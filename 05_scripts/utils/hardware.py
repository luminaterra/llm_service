# /srv/llm_service/05_scripts/utils/ - 实用工具模块
# 包含硬件检测、参数验证和其他实用函数

# hardware.py - 硬件检测工具
import subprocess
import platform
import json
from typing import Dict, Any, Optional

def detect_hardware() -> Dict[str, Any]:
    """检测硬件配置并返回优化建议"""
    hw_info = {
        "cpu": "Unknown",
        "gpu_nvidia": "Unknown", 
        "gpu_intel": "Unknown",
        "ram_gb": 0,
        "quantization_recommendations": {}
    }
    
    # 检查 GPU (NVIDIA)
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", 
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            lines = result.stdout.strip().split('\n')
            for line in lines:
                parts = line.split(', ')
                if len(parts) >= 2:
                    hw_info["gpu_nvidia"] = parts[0]
                    hw_info["driver_version"] = parts[1] if len(parts) > 1 else "Unknown"
                    mem_str = parts[2] if len(parts) > 2 else "0"
                    try:
                        hw_info["gpu_memory_gb"] = int(mem_str) / 1024
                    except:
                        hw_info["gpu_memory_gb"] = 0
    except Exception:
        pass
    
    # 检查系统内存
    try:
        with open("/proc/meminfo", "r") as f:
            meminfo = f.read()
        for line in meminfo.split("\n"):
            if "MemTotal:" in line:
                mem_kb = int(line.split(":")[1].split()[0])
                hw_info["ram_gb"] = round(mem_kb / 1024 / 1024, 1)
                break
    except Exception:
        pass
    
    # 根据硬件确定量化建议
    if hw_info["gpu_memory_gb"] >= 16:
        hw_info["quantization_recommendations"]["primary_model"] = "Q4_K_M or Q5_K_M (full precision)"
        hw_info["quantization_recommendations"]["reasoning_model"] = "Q4_K_M or unquantized"
    elif hw_info["gpu_memory_gb"] >= 8:
        hw_info["quantization_recommendations"]["primary_model"] = "Q3_K_M (best balance)"
        hw_info["quantization_recommendations"]["reasoning_model"] = "Q3_K_M + CPU offload (gpu-layers 20-30)"
        hw_info["quantization_recommendations"]["lightweight"] = "Q4_K_M"
    elif hw_info["gpu_memory_gb"] >= 4:
        hw_info["quantization_recommendations"]["primary_model"] = "Q2_K or Q3"
        hw_info["quantization_recommendations"]["reasoning_model"] = "Q4 or CPU offload"
        hw_info["quantization_recommendations"]["lightweight"] = "Q4_K_M"
    else:
        hw_info["quantization_recommendations"]["primary_model"] = "CPU only (llama-cpp-python)"
        hw_info["quantization_recommendations"]["reasoning_model"] = "CPU only"
    
    return hw_info

def check_ollama_status(base_url: str = "http://localhost:11434") -> Dict[str, Any]:
    """检查Ollama后端状态"""
    import httpx
    try:
        resp = httpx.get(f"{base_url}/api/tags", timeout=5.0)
        if resp.status_code == 200:
            models = resp.json().get("models", [])
            return {"status": "online", "models": [m["name"] for m in models]}
        else:
            return {"status": "degraded", "models": []}
    except Exception:
        return {"status": "unreachable", "models": []}
