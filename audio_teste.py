import sounddevice as sd

def listar_dispositivos_audio():
    print("--- Dispositivos de Entrada (Microfones/Captura) ---")
    dispositivos = sd.query_devices()
    
    for indice, dispositivo in enumerate(dispositivos):
        # Filtramos para mostrar apenas dispositivos que têm canais de entrada (input)
        if dispositivo['max_input_channels'] > 0:
            print(f"Índice [{indice}]: {dispositivo['name']} (Canais: {dispositivo['max_input_channels']})")

if __name__ == "__main__":
    listar_dispositivos_audio()
