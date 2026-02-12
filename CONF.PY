# config.py - Configuración avanzada

# API Keys para servicios de IA reales (opcional)
API_KEYS = {
    "replicate": "tu_api_key_replicate",
    "stability_ai": "tu_api_key_stability",
    "openai": "tu_api_key_openai",
}

# Configuración de modelos
MODELOS_IA = {
    "mejora_imagen": "stability-ai/sdxl",
    "super_resolucion": "nightmareai/real-esrgan",
    "restauracion": "sczhou/codeformer",
    "estilo_artistico": "stability-ai/stable-diffusion",
}

# Configuración del negocio
NEGOCIO = {
    "nombre": "IA PhotoPro",
    "slogan": "Transforma tus recuerdos con IA",
    "moneda": "PEN",
    "impuesto": 0.18,  # IGV Peru
    "comision_yape": 0.029,  # 2.9%
}

# Mensajes personalizables
MENSAJES = {
    "bienvenida": "✨ ¡Bienvenido a la revolución de la fotografía con IA!",
    "exito_procesamiento": "✅ ¡Tu imagen ha sido mejorada mágicamente!",
    "error_procesamiento": "❌ Lo sentimos, hubo un error. Intenta nuevamente.",
}

# Límites
LIMITES = {
    "max_tamano_imagen": 20 * 1024 * 1024,  # 20MB
    "max_tamano_video": 50 * 1024 * 1024,   # 50MB
    "max_procesamientos_diarios": 50,
    "max_creditos_gratis": 10,
}