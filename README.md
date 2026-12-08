# Blue Recorder

Gravador de tela para Windows com interface em PyQt6, motor de captura em FFmpeg,
ícone na bandeja do sistema e inicialização automática com o Windows.

![Janela principal](docs/screenshots/main-window.png)

## Recursos

- Captura de tela cheia ou de uma **região selecionada** com o mouse
- Formatos de saída: **MP4, MKV, AVI, WEBM**
- Gravação **com ou sem áudio** (microfone ou som do sistema)
- Cronômetro em tempo real durante a gravação
- Configurações avançadas de **FPS, bitrate e preset de vídeo**
- **Ícone na bandeja do sistema (tray)** com menu de acesso rápido
- **Iniciar com o Windows** (registro automático no sistema, opcional)
- Minimiza para a bandeja ao fechar a janela

## Capturas de tela

| Gravando | Configurações |
| --- | --- |
| ![Gravando](docs/screenshots/recording.png) | ![Configurações](docs/screenshots/settings-dialog.png) |

## Requisitos

- Windows 10/11
- Python 3.10 ou superior
- [FFmpeg](https://ffmpeg.org/) disponível no `PATH` (essencial para a gravação)

> Sem o FFmpeg no `PATH` a interface abre, mas o botão de gravar não produz arquivo.

## Como executar

### Forma rápida (recomendada)

Execute o `run.bat`. Ele:

1. Verifica o Python;
2. Cria/valida o ambiente virtual `.venv` (recriando se estiver corrompido);
3. Instala as dependências do `requirements.txt`;
4. Checa o FFmpeg e as DLLs do PyQt6;
5. Inicia a aplicação.

```bat
run.bat
```

### Forma manual

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Para iniciar já minimizado na bandeja:

```bat
python main.py --tray
```

## Bandeja do sistema e inicialização automática

O ícone na bandeja oferece:

- **Mostrar Janela** / ocultar ao clicar ou dar duplo clique no ícone;
- **Iniciar / Parar Gravação** sem abrir a janela;
- **Iniciar com o Windows** (chave `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`);
- **Sair**.

O início automático também pode ser ligado/desligado em **Configurações → Iniciar com o Windows (bandeja)**.
Ao iniciar com o Windows, o app sobe oculto diretamente na bandeja.

## Estrutura do projeto

```
BlueRecorder/
├── assets/                 # Ícones (png/ico)
├── docs/
│   └── screenshots/        # Prints demonstrativos
├── audio_bridge.py         # Ponte de áudio do sistema
├── audio_manager.py        # Detecção/gestão de dispositivos de áudio
├── autostart.py            # Registro de início automático no Windows
├── main.py                 # Interface (janela, tray, diálogo)
├── recorder.py             # Thread de gravação via FFmpeg
├── settings_manager.py     # Persistência de configurações
├── styles.py               # Tema/estilos (QSS)
├── requirements.txt
└── run.bat                 # Inicializador com checagens
```

## Solução de problemas

- **O app não abre pelo `run.bat`**: o `.venv` pode estar apontando para um Python
  removido. O `run.bat` já recria o ambiente automaticamente nesse caso.
- **"FFmpeg não encontrado"**: instale o FFmpeg e adicione a pasta `bin` ao `PATH`.
- **Microfone sem som**: verifique *Configurações → Privacidade → Microfone* e permita
  que aplicativos de área de trabalho acessem o microfone.
