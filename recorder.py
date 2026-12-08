import os
import sys
import subprocess
import datetime
import shutil
import threading
import time
from PyQt6.QtCore import QThread, pyqtSignal

class RecorderThread(QThread):
    status_changed = pyqtSignal(str)
    finished_recording = pyqtSignal(str)
    timer_updated = pyqtSignal(str) # Novo sinal para o tempo decorrido

    def __init__(self, output_format="mp4", fps=30, resolution="1920x1080", 
                 use_audio=False, region=None, output_dir=".", audio_device=None,
                 audio_bitrate="192k", audio_samplerate=48000, video_preset="ultrafast"):
        super().__init__()
        self.output_format = output_format.lower()
        self.fps = fps
        self.resolution = resolution
        self.use_audio = use_audio
        self.region = region 
        self.audio_device = audio_device
        self.output_dir = output_dir
        self.audio_bitrate = audio_bitrate
        self.audio_samplerate = audio_samplerate
        self.video_preset = video_preset
        
        self.process = None
        self.bridge_process = None
        self.is_running = False
        self.audio_bridge_mode = False

        self.start_time = None
        self.is_recording = False
        
    def run(self):
        self.is_recording = True
        self.start_time = datetime.datetime.now()
        
        # Thread separada para o cronômetro
        timer_thread = threading.Thread(target=self.update_timer)
        timer_thread.start()

        timestamp = self.start_time.strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"rec_{timestamp}.{self.output_format}"
        output_file = os.path.join(self.output_dir, filename)
        log_file = os.path.join(self.output_dir, "ffmpeg_log.txt")

        # Garante que o diretório de destino existe
        if not os.path.exists(self.output_dir):
            try: 
                os.makedirs(self.output_dir)
            except Exception as e: 
                self.status_changed.emit(f"Erro: Pasta inacessível. {e}")
                return

        if not shutil.which("ffmpeg"):
            self.status_changed.emit("Erro: FFmpeg não encontrado no PATH.")
            return

        cmd = self.get_ffmpeg_command(output_file)
        if not cmd:
            self.status_changed.emit("Erro: OS não suportado.")
            return

        with open(log_file, "w", encoding="utf-8", errors="ignore") as f_log:
            try:
                self.is_running = True
                self.process = subprocess.Popen(
                    cmd, 
                    stdin=subprocess.PIPE, 
                    stdout=subprocess.DEVNULL, 
                    stderr=f_log, 
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                )
                
                # Se estivermos em modo Bridge, iniciamos o bridge AGORA que o FFmpeg está escutando
                if self.audio_bridge_mode:
                    bridge_script = os.path.join(os.path.dirname(__file__), "audio_bridge.py")
                    python_exe = sys.executable
                    device_pure_name = self.audio_device.replace("bridge:", "")
                    
                    self.bridge_process = subprocess.Popen(
                        [python_exe, bridge_script, device_pure_name, "12345", str(self.audio_samplerate)],
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                
                self.status_changed.emit("Gravando...")
                self.process.wait()
            except Exception as e:
                self.status_changed.emit(f"Erro Crítico: {str(e)}")
            finally:
                self.is_recording = False
                self.is_running = False
                if self.bridge_process:
                    try: self.bridge_process.terminate()
                    except: pass

        # Validação pós-processamento (fora do bloco 'with' do log)
        if os.path.exists(output_file) and os.path.getsize(output_file) > 1000:
            if os.path.exists(log_file): 
                try: os.remove(log_file)
                except: pass
            self.finished_recording.emit(output_file)
        else:
            # Tenta diagnosticar a falha lendo o log gerado
            try:
                if os.path.exists(log_file):
                    with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                        lines = f.readlines()
                        error_detail = lines[-1] if lines else "Erro desconhecido no FFmpeg."
                    self.status_changed.emit(f"Erro: {error_detail.strip()[:60]}")
                else:
                    self.status_changed.emit("Erro: O arquivo não foi gerado.")
            except:
                self.status_changed.emit("Erro ao gerar o arquivo de saída.")

    def update_timer(self):
        """Atualiza o cronômetro a cada segundo enquanto grava"""
        while self.is_recording:
            if self.start_time:
                elapsed = datetime.datetime.now() - self.start_time
                seconds = int(elapsed.total_seconds())
                minutes, seconds = divmod(seconds, 60)
                hours, minutes = divmod(minutes, 60)
                self.timer_updated.emit(f"{hours:02}:{minutes:02}:{seconds:02}")
            time.sleep(1)

    def stop(self):
        if self.process and self.process.poll() is None:
            try:
                # Tentativa de parada graciosa com 'q'
                if self.process.stdin and not self.process.stdin.closed:
                    self.process.stdin.write('q\n')
                    self.process.stdin.flush()
                    self.process.stdin.close()
                
                # Aguarda o fechamento do arquivo (metadados MP4)
                self.process.wait(timeout=3)
            except (OSError, BrokenPipeError, subprocess.TimeoutExpired, AttributeError):
                # Se o FFmpeg já morreu ou o pipe quebrou, limpamos o processo
                if self.process:
                    try: self.process.kill()
                    except: pass
        
        # Garante que a ponte de áudio seja encerrada
        if self.bridge_process:
            try: 
                self.bridge_process.terminate()
                self.bridge_process.wait(timeout=1)
            except: 
                try: self.bridge_process.kill()
                except: pass

    def get_ffmpeg_command(self, output_file):
        scale_filter = "pad=ceil(iw/2)*2:ceil(ih/2)*2"

        if sys.platform.startswith("win32"):
            # Determina os parâmetros de região se houver
            region_params = []
            if self.region:
                x, y, w, h = self.region
                region_params = ['-offset_x', str(x), '-offset_y', str(y), '-video_size', f"{w}x{h}"]
            
            cmd = [
                'ffmpeg', '-y',
                '-f', 'gdigrab', 
                '-rtbufsize', '500M'
            ]
            
            cmd.extend(region_params)
            
            cmd.extend([
                '-framerate', str(self.fps),
                '-draw_mouse', '1',
                '-i', 'desktop'
            ])

            if self.use_audio and self.audio_device:
                # Configuração de Áudio para Windows via Bridge ou DirectShow
                if self.audio_device.startswith("bridge:"):
                    self.audio_bridge_mode = True
                    port = 12345
                    # Comando FFmpeg para ouvir o bridge via UDP
                    cmd.extend(['-f', 's16le', '-ac', '2', '-ar', str(self.audio_samplerate), '-i', f'udp://127.0.0.1:{port}?fifo_size=2000000&overrun_nonfatal=1'])
                else:
                    target_audio = self.audio_device
                    if not target_audio.startswith("audio="):
                        target_audio = f"audio={target_audio}"
                    cmd.extend(['-f', 'dshow', '-thread_queue_size', '2048', '-i', target_audio])

                # Encoders e Output
                cmd.extend([
                    '-c:v', 'libx264',
                    '-c:a', 'aac', '-b:a', self.audio_bitrate, 
                    '-af', "aresample=async=1000:min_hard_comp=0.010000:first_pts=0", 
                    '-vf', scale_filter,
                    '-pix_fmt', 'yuv420p',
                    '-preset', self.video_preset,
                    '-vsync', 'cfr', # Force constant frame rate for stability
                    output_file
                ])
            else:
                # Sem áudio
                cmd.extend([
                    '-c:v', 'libx264',
                    '-vf', scale_filter,
                    '-pix_fmt', 'yuv420p',
                    '-preset', self.video_preset,
                    output_file
                ])
            return cmd

        elif sys.platform.startswith("linux"):
            display = os.environ.get("DISPLAY", ":0.0")
            cmd = [
                'ffmpeg', '-y',
                '-f', 'x11grab', '-framerate', str(self.fps)
            ]

            if self.region:
                x, y, w, h = self.region
                cmd.extend(['-video_size', f"{w}x{h}", '-i', f"{display}+{x},{y}"])
            else:
                cmd.extend(['-video_size', self.resolution, '-i', display])

            # Configuração de Áudio para Linux (PulseAudio)
            if self.use_audio:
                # Usa 'default' ou o dispositivo mapeado no pulse do seu AudioManager
                device_id = self.audio_device if self.audio_device else 'default'
                cmd.extend(['-f', 'pulse', '-thread_queue_size', '1024', '-i', device_id])
                cmd.extend([
                    '-c:v', 'libx264',
                    '-c:a', 'aac', '-b:a', '128k',
                    '-vf', scale_filter,
                    '-pix_fmt', 'yuv420p',
                    '-preset', 'ultrafast',
                    output_file
                ])
            else:
                cmd.extend([
                    '-c:v', 'libx264',
                    '-vf', scale_filter,
                    '-pix_fmt', 'yuv420p',
                    '-preset', 'ultrafast',
                    output_file
                ])
            return cmd
            
        return None