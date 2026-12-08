import sys
import subprocess
import shutil
import os

class AudioManager:
    def __init__(self):
        self.platform = sys.platform
        self.ffmpeg_path = shutil.which("ffmpeg")
        
    def check_system_dependencies(self):
        """Verifica se o motor principal (FFmpeg) está presente."""
        if not self.ffmpeg_path:
            return False, "FFmpeg não encontrado. Por favor, instale via 'winget install ffmpeg' ou pelo site oficial."
        return True, "Sistema pronto."

    def get_audio_inputs(self):
        """Retorna lista de nomes limpos de microfones e entradas disponíveis (Compatibilidade)."""
        complex_list = self._get_windows_devices_complex("audio")
        devices = [d[0] for d in complex_list]
        
        # Vasculha o Registro (Fallback)
        reg_devices = self._get_windows_registry_devices("Capture")
        for d in reg_devices:
            if d not in devices:
                devices.append(d)
                
        if not devices and self.platform.startswith("win32"):
            print("[DEBUG] Nenhum dispositivo de entrada encontrado nem no Registro.")
        elif self.platform.startswith("linux"):
            devices = self._get_linux_pulse_devices("sources")
            
        return devices

    def get_system_outputs(self):
        """Tenta encontrar o áudio do sistema (Loopback/Stereo Mix) retornando dicts."""
        if self.platform.startswith("win32"):
            devices = []
            raw_dshow = self._get_windows_devices_complex("audio")
            # Palavras-chave para som do sistema
            keywords = ["stereo mix", "mixagem estéreo", "loopback", "what u hear", "wave out", "speakers", "alto-falantes", "output"]
            
            for name, moniker in raw_dshow:
                if any(k in name.lower() for k in keywords):
                    devices.append({"name": name, "id": moniker})

            try:
                import sounddevice as sd
                for d in sd.query_devices():
                    if d['max_input_channels'] > 0 and any(k in d['name'].lower() for k in keywords):
                        if not any(x['name'] == d['name'] for x in devices):
                            devices.append({"name": d['name'], "id": d['name']})
            except:
                pass
                
            return devices
            
        elif self.platform.startswith("linux"):
            linux_raw = self._get_linux_pulse_devices("sinks", monitor=True)
            return [{"name": dev, "id": dev} for dev in linux_raw]
            
        return []

    def _get_windows_devices_complex(self, type_filter="audio"):
        """Captura Nome Amigável e Moniker do FFmpeg tratando falhas de enums e encodings."""
        if not self.ffmpeg_path or not self.platform.startswith("win32"): return []
        
        try:
            result = subprocess.run(
                [self.ffmpeg_path, '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
                stderr=subprocess.PIPE, 
                stdout=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            # Decodifica tentando UTF-8 com fallback para CP1252 (Padrão Windows BR)
            try:
                output = result.stderr.decode('utf-8')
            except UnicodeDecodeError:
                output = result.stderr.decode('cp1252', errors='ignore')

            # BLINDAGEM CRÍTICA: Se o FFmpeg avisar que não conseguiu enumerar áudio (bug de privacidade/driver)
            # Interrompemos o parser imediatamente para forçar o uso dos fallbacks estáveis.
            if "Could not enumerate audio only devices" in output and type_filter == "audio":
                return []

            devices = [] # Lista de tuplas (FriendlyName, Moniker)
            target_sections = ["DirectShow audio devices", "DirectShow video devices"]
            current_target = target_sections[0] if type_filter == "audio" else target_sections[1]
            in_section = False
            last_name = None
            
            for line in output.splitlines():
                line_str = line.strip()
                
                if current_target in line_str:
                    in_section = True
                    continue
                
                if in_section and "DirectShow" in line_str and current_target not in line_str:
                    break

                if in_section:
                    # Isolamento do Moniker (Alternative name)
                    if "Alternative name" in line_str and "\"" in line_str and last_name:
                        moniker = line_str.split("\"")[1]
                        devices.append((last_name, moniker))
                        last_name = None
                    # Isolamento de Nome Amigável
                    elif "\"" in line_str:
                        if last_name: 
                            devices.append((last_name, last_name))
                        last_name = line_str.split("\"")[1]
                    elif "[" not in line_str and line_str == "":
                        if last_name: devices.append((last_name, last_name))
                        break
            return devices
        except:
            return []

    def is_privacy_blocked(self):
        """Verifica se a privacidade do Windows pode estar bloqueando o FFmpeg."""
        if not self.platform.startswith("win32"): return False
        
        try:
            # Se o FFmpeg avisou que não pôde enumerar dispositivos, é um forte indício
            result = subprocess.run(
                [self.ffmpeg_path, '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
                stderr=subprocess.PIPE, 
                stdout=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            output = result.stderr.decode('cp1252', errors='ignore')
            if "Could not enumerate audio only devices" in output:
                return True
        except:
            pass
        return False

    def _get_windows_registry_devices(self, direction="Capture"):
        """Vasculha o registro do Windows (MMDevices) por dispositivos de áudio ativos."""
        if not self.platform.startswith("win32"): return []
        import winreg
        
        devices = []
        try:
            base_path = f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\MMDevices\\Audio\\{direction}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as base_key:
                subkeys_count, _, _ = winreg.QueryInfoKey(base_key)
                
                for i in range(subkeys_count):
                    guid = winreg.EnumKey(base_key, i)
                    try:
                        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{base_path}\\{guid}") as dev_key:
                            state, _ = winreg.QueryValueEx(dev_key, "DeviceState")
                            if state != 1: continue # 1 = Ativo
                            
                        prop_path = f"{base_path}\\{guid}\\Properties"
                        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, prop_path) as prop_key:
                            name, _ = winreg.QueryValueEx(prop_key, "{a45c2582-df1c-4efd-8020-67d146a850e0},2")
                            if name: devices.append(name)
                    except:
                        continue
        except Exception as e:
            print(f"[DEBUG REGISTRY] Falha na busca do registro: {e}")
            
        return list(set(devices))

    def _get_sounddevice_fallbacks(self, keywords=None):
        """Tenta encontrar dispositivos via sounddevice para complementar a lista."""
        devices = []
        if keywords is None:
            keywords = []
            
        try:
            import sounddevice as sd
            for d in sd.query_devices():
                # Apenas dispositivos com canais de entrada podem ser usados para gravação
                if d['max_input_channels'] > 0:
                    name = d['name']
                    # Se não foi filtrado via keywords, ou se bate com keywords
                    if not keywords or any(k in name.lower() for k in keywords):
                        # Marcamos como bridge se não for um nome comum de dshow ou se dshow estiver bloqueado
                        devices.append({
                            "name": name, 
                            "id": f"bridge:{name}" if self.is_privacy_blocked() else name
                        })
        except:
            pass
        return devices

    def _get_linux_pulse_devices(self, pulse_type, monitor=False):
        """Usa pactl do PulseAudio para listar dispositivos no Linux."""
        try:
            cmd = ["pactl", "list", "short", pulse_type]
            result = subprocess.run(cmd, capture_output=True, text=True)
            devices = []
            for line in result.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2:
                    name = parts[1]
                    if monitor and ".monitor" in name:
                        devices.append(name)
                    elif not monitor and ".monitor" not in name:
                        devices.append(name)
            return devices
        except:
            return ["default"]

    def get_best_audio_setup(self):
        """Retorna mapeamento consolidado no formato de dicionários para a UI."""
        inputs = []
        
        if self.platform.startswith("win32"):
            # Puxa os dados complexos do DirectShow
            raw_inputs = self._get_windows_devices_complex("audio")
            for name, moniker in raw_inputs:
                inputs.append({"name": name, "id": moniker})
                
            # Completa com o Registro do Windows se não estiver na lista do dshow
            reg_inputs = self._get_windows_registry_devices("Capture")
            for name in reg_inputs:
                if not any(x['name'] == name for x in inputs):
                    dev_id = name
                    if self.is_privacy_blocked():
                        dev_id = f"bridge:{name}"
                    inputs.append({"name": name, "id": dev_id})
                    
            # Se ainda estiver vazio ou bloqueado, tenta o fallback via sounddevice (Bridge)
            if not inputs or self.is_privacy_blocked():
                for dev in self._get_sounddevice_fallbacks():
                    if not any(x['name'] == dev['name'] for x in inputs):
                        # Nesse modo, forçamos o ID a ser bridge:Nome
                        dev['id'] = f"bridge:{dev['name']}"
                        inputs.append(dev)
        else:
            # Linux Fallback
            linux_inputs = self.get_audio_inputs()
            for name in linux_inputs:
                inputs.append({"name": name, "id": name})

        outputs = self.get_system_outputs()
        for dev in outputs:
            # Qualquer output capturado via sounddevice no Windows precisa de bridge se o dshow estiver cego
            if self.is_privacy_blocked() and not dev['id'].startswith("bridge:"):
                dev['id'] = f"bridge:{dev['name']}"

        setup = {
            "primary_mic": inputs[0] if inputs else None,
            "system_audio": outputs[0] if outputs else None,
            "all_inputs": inputs,
            "all_outputs": outputs,
            "privacy_blocked": self.is_privacy_blocked()
        }
        return setup

    def get_troubleshooting_hint(self):
        """Retorna uma dica técnica caso o hardware falte."""
        if self.platform.startswith("win32"):
            if not self.ffmpeg_path:
                return "FFmpeg não instalado. Execute: winget install ffmpeg"
            
            try:
                res = subprocess.run(["sc", "query", "AudioSrv"], capture_output=True, text=True)
                if "RUNNING" not in res.stdout:
                    return "Serviço de Áudio do Windows está parado."
            except: pass

            inputs = self.get_audio_inputs()
            if not inputs:
                return ("Nenhum microfone detectado. Verifique: \n"
                        "1. Configurações de Privacidade > Microfone (Permitir acesso)\n"
                        "2. Se o dispositivo está ativo no Painel de Controle de Som\n"
                        "3. Instale drivers virtuais como VB-Cable se necessário.")
        
        return "Verifique os drivers de som do sistema."

    def try_install_pyaudio(self):
        """Tenta instalar dinamicamente o PyAudio para recursos de pico de áudio (VUMeter) futuros."""
        try:
            import pyaudio
            return True, "PyAudio já instalado."
        except ImportError:
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "pyaudio"])
                return True, "PyAudio instalado com sucesso."
            except:
                return False, "Falha ao instalar PyAudio. Verifique ferramentas de compilação ou permissões."