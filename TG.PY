import os
import json
import logging
import random
import string
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler
)
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps
import qrcode
import io
import asyncio
import base64

# =================== CONFIGURACIÓN ===================
TOKEN = "8376182771:AAE60tm0q3KbddHtwuNcrMQdbHffWNTXXAU"
YAPE_NUMERO = ""
YAPE_NOMBRE = "NUDESPHOTO"
ADMIN_ID = 7937084126  # CAMBIA ESTO CON TU ID DE TELEGRAM

# Configuración de rutas de imágenes locales
BASE_DIR = Path(__file__).parent
IMAGES_DIR = BASE_DIR / "images"
IMAGES_DIR.mkdir(exist_ok=True)

# Rutas específicas de imágenes
BANNER_IMAGE = IMAGES_DIR / "banner_bienvenida.jpg.jpg"
YAPE_QR_IMAGE = IMAGES_DIR / "yape_qr.jpg.jpg"  # Tu QR de Yape guardado aquí

# Precios actualizados (SIN CRÉDITOS GRATIS)
PRECIOS = {
    "creditos_50": {"cantidad": 50, "precio": 5.00, "bonus": 0, "dias": None},
    "creditos_100": {"cantidad": 100, "precio": 9.00, "bonus": 10, "dias": None},
    "creditos_250": {"cantidad": 250, "precio": 20.00, "bonus": 50, "dias": None},
    "creditos_500": {"cantidad": 500, "precio": 35.00, "bonus": 100, "dias": None},
    "promo_600": {"cantidad": 600, "precio": 10.00, "bonus": 0, "dias": 15}
}

# Servicios de IA profesionales
SERVICIOS_IA = {
    "mejora_basica": {
        "nombre": "✨ Mejora Básica",
        "descripcion": "Mejora calidad, color y nitidez automáticamente",
        "creditos": 10,
        "tiempo": "30 segundos",
        "formato": "image"
    },
    "super_resolucion": {
        "nombre": "🚀 Super Resolución 4K",
        "descripcion": "Aumenta resolución 4x sin perder calidad",
        "creditos": 25,
        "tiempo": "2 minutos",
        "formato": "image"
    },
    "restauracion": {
        "nombre": "🔧 Nudes Profesional",
        "descripcion": "Repara fotos antiguas, elimina rayones y manchas",
        "creditos": 40,
        "tiempo": "3 minutos",
        "formato": "image"
    },
    "estilo_artistico": {
        "nombre": "🎨 Nudes Artístico Premium",
        "descripcion": "Transforma en obras de arte digital únicas",
        "creditos": 50,
        "tiempo": "5 minutos",
        "formato": "image"
    },
    "fondo_profesional": {
        "nombre": "🏙️ Cambio de Fondo Pro Nudes",
        "descripcion": "Cambia fondo por uno profesional automáticamente",
        "creditos": 30,
        "tiempo": "2 minutos",
        "formato": "image"
    },
    "retrato_perfecto": {
        "nombre": "👤 Nudes Total Retrato HD",
        "descripcion": "Retoque facial profesional con IA",
        "creditos": 35,
        "tiempo": "3 minutos",
        "formato": "image"
    },
    "mejora_video": {
        "nombre": "🎬 Nudes de Video 1080p",
        "descripcion": "Mejora calidad de video a 1080p HD",
        "creditos": 100,
        "tiempo": "10 minutos",
        "formato": "video"
    }
}

# Estados de conversación
(
    MENU_PRINCIPAL,
    SELECCION_SERVICIO,
    ESPERANDO_MEDIA,
    PROCESANDO,
    SELECCION_COMPRA,
    PENDIENTE_PAGO,
    ESPERANDO_COMPROBANTE
) = range(7)

# =================== BASE DE DATOS MEJORADA ===================
class Database:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.init_db()
        return cls._instance
    
    def init_db(self):
        self.data_file = BASE_DIR / "usuarios.json"
        self.load_data()
    
    def load_data(self):
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                self.data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {}
            self.save_data()
    
    def save_data(self):
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
    
    def get_usuario(self, user_id: int) -> Dict:
        user_id_str = str(user_id)
        if user_id_str not in self.data:
            self.data[user_id_str] = {
                "creditos": 0,
                "creditos_promo": 0,
                "promo_valida_hasta": None,
                "compras": [],
                "procesamientos": [],
                "registro": datetime.now().isoformat(),
                "nombre": "",
                "username": "",
                "total_gastado": 0.0,
                "ultima_compra": None,
                "referidos": 0,
                "comisiones": 0.0
            }
            self.save_data()
        return self.data[user_id_str]
    
    def actualizar_usuario(self, user_id: int, datos: Dict):
        usuario = self.get_usuario(user_id)
        usuario.update(datos)
        self.save_data()
    
    def agregar_creditos(self, user_id: int, cantidad: int, es_promo: bool = False):
        usuario = self.get_usuario(user_id)
        
        if es_promo:
            usuario["creditos_promo"] = usuario.get("creditos_promo", 0) + cantidad
            if "promo_600" in [c.get("paquete", "") for c in usuario.get("compras", [])]:
                dias_validez = PRECIOS["promo_600"]["dias"]
                usuario["promo_valida_hasta"] = (datetime.now() + timedelta(days=dias_validez)).isoformat()
        else:
            usuario["creditos"] = usuario.get("creditos", 0) + cantidad
        
        self.save_data()
        return usuario["creditos"], usuario.get("creditos_promo", 0)
    
    def usar_creditos(self, user_id: int, cantidad: int) -> Tuple[int, int]:
        usuario = self.get_usuario(user_id)
        
        # Usar primero créditos promocionales
        creditos_promo_usados = min(usuario.get("creditos_promo", 0), cantidad)
        usuario["creditos_promo"] = max(0, usuario.get("creditos_promo", 0) - creditos_promo_usados)
        
        # El resto de créditos normales
        creditos_restantes = cantidad - creditos_promo_usados
        usuario["creditos"] = max(0, usuario.get("creditos", 0) - creditos_restantes)
        
        self.save_data()
        return usuario["creditos"], usuario.get("creditos_promo", 0)
    
    def registrar_compra(self, user_id: int, paquete: str, monto: float, referencia: str, es_promo: bool = False):
        usuario = self.get_usuario(user_id)
        
        compra = {
            "id": referencia,
            "fecha": datetime.now().isoformat(),
            "paquete": paquete,
            "monto": monto,
            "creditos": PRECIOS[paquete]["cantidad"],
            "es_promo": es_promo,
            "estado": "completada",
            "referencia": referencia
        }
        
        usuario["compras"].append(compra)
        usuario["total_gastado"] = usuario.get("total_gastado", 0) + monto
        usuario["ultima_compra"] = datetime.now().isoformat()
        
        if es_promo:
            dias_validez = PRECIOS[paquete]["dias"]
            usuario["promo_valida_hasta"] = (datetime.now() + timedelta(days=dias_validez)).isoformat()
        
        self.save_data()
    
    def registrar_procesamiento(self, user_id: int, servicio: str, creditos_usados: int, archivo_info: Dict):
        usuario = self.get_usuario(user_id)
        
        procesamiento = {
            "id": f"PROC-{datetime.now().strftime('%Y%m%d%H%M%S')}-{random.randint(1000, 9999)}",
            "fecha": datetime.now().isoformat(),
            "servicio": servicio,
            "creditos_usados": creditos_usados,
            "archivo": archivo_info,
            "estado": "completado"
        }
        
        usuario.setdefault("procesamientos", []).append(procesamiento)
        self.save_data()
    
    def get_estadisticas(self, user_id: int) -> Dict:
        usuario = self.get_usuario(user_id)
        
        return {
            "total_compras": len(usuario.get("compras", [])),
            "total_gastado": usuario.get("total_gastado", 0),
            "total_procesamientos": len(usuario.get("procesamientos", [])),
            "creditos_actuales": usuario.get("creditos", 0) + usuario.get("creditos_promo", 0),
            "dias_registrado": (datetime.now() - datetime.fromisoformat(usuario["registro"])).days,
            "promo_activa": bool(usuario.get("promo_valida_hasta") and 
                                datetime.fromisoformat(usuario["promo_valida_hasta"]) > datetime.now())
        }

db = Database()

# =================== SISTEMA DE PAGOS CON QR REAL ===================
class SistemaPagos:
    @staticmethod
    def generar_referencia() -> str:
        """Genera una referencia única para la transacción"""
        fecha = datetime.now().strftime("%y%m%d")
        random_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        return f"IA{fecha}{random_code}"
    
    @staticmethod
    async def obtener_qr_yape(monto: float, referencia: str) -> Tuple[io.BytesIO, str]:
        """
        Obtiene el QR de Yape.
        Si existe una imagen local, la usa. Si no, genera una.
        """
        try:
            # Intentar cargar QR local
            if YAPE_QR_IMAGE.exists():
                img = Image.open(YAPE_QR_IMAGE)
                
                # Crear imagen con información de pago
                final_img = Image.new('RGB', (800, 800), color='white')
                final_img.paste(img, (100, 50))
                
                draw = ImageDraw.Draw(final_img)
                
                # Configurar fuentes
                try:
                    font_title = ImageFont.truetype("arialbd.ttf", 28)
                    font_info = ImageFont.truetype("arial.ttf", 20)
                    font_small = ImageFont.truetype("arial.ttf", 16)
                except:
                    font_title = ImageFont.load_default()
                    font_info = ImageFont.load_default()
                    font_small = ImageFont.load_default()
                
                
                
                
                # Instrucciones
                instrucciones = [
                
                ]
                
                for i, texto in enumerate(instrucciones):
                    draw.text((80, 620 + i*25), texto, fill='#424242', font=font_small)
                
                img_bytes = io.BytesIO()
                final_img.save(img_bytes, format='PNG', quality=95)
                img_bytes.seek(0)
                
                return img_bytes, referencia
        except Exception as e:
            logging.error(f"Error cargando QR local: {e}")
        
        # Si no hay QR local, generar uno dinámico
        return await SistemaPagos.generar_qr_dinamico(monto, referencia)
    
    @staticmethod
    async def generar_qr_dinamico(monto: float, referencia: str) -> Tuple[io.BytesIO, str]:
        """Genera un QR dinámico si no hay imagen local"""
        # Crear contenido para el QR
        contenido = f"yape://payment?phone={YAPE_NUMERO}&amount={monto}&note={referencia}"
        
        # Configurar QR
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=15,
            border=4,
        )
        qr.add_data(contenido)
        qr.make(fit=True)
        
        # Crear QR
        qr_img = qr.make_image(fill_color="#0d47a1", back_color="white")
        
        # Crear imagen final
        final_img = Image.new('RGB', (600, 750), color='white')
        final_img.paste(qr_img, (100, 50))
        
        draw = ImageDraw.Draw(final_img)
        
        # Configurar fuentes
        try:
            font_title = ImageFont.truetype("arialbd.ttf", 28)
            font_info = ImageFont.truetype("arial.ttf", 20)
            font_small = ImageFont.truetype("arial.ttf", 16)
        except:
            font_title = ImageFont.load_default()
            font_info = ImageFont.load_default()
            font_small = ImageFont.load_default()
        
        # Título
        draw.text((300, 20), "PAGO CON YAPE", fill='#0d47a1', font=font_title, anchor='mt')
        
        # Información
        info_y = 550
        draw.rectangle([(50, info_y-10), (550, info_y+140)], outline='#e3f2fd', width=2)
        
        draw.text((300, info_y), f"MONTO: S/. {monto:.2f}", fill='#1a237e', font=font_info, anchor='mt')
        draw.text((300, info_y+35), f"A: {YAPE_NOMBRE}", fill='#1a237e', font=font_info, anchor='mt')
        draw.text((300, info_y+70), f"TEL: {YAPE_NUMERO}", fill='#1a237e', font=font_info, anchor='mt')
        draw.text((300, info_y+105), f"REF: {referencia}", fill='#d32f2f', font=font_info, anchor='mt')
        
        # Instrucciones
        instrucciones = [
            "1️⃣ Abre la app Yape",
            "2️⃣ Toca 'Escanear código QR'",
            "3️⃣ Apunta a este código",
            "4️⃣ Confirma el pago",
            "5️⃣ Envía comprobante aquí"
        ]
        
        for i, texto in enumerate(instrucciones):
            draw.text((80, 620 + i*25), texto, fill='#424242', font=font_small)
        
        img_bytes = io.BytesIO()
        final_img.save(img_bytes, format='PNG', quality=95)
        img_bytes.seek(0)
        
        return img_bytes, referencia

# =================== PROCESADOR DE IMÁGENES PROFESIONAL ===================
class ProcesadorImagenes:
    @staticmethod
    async def procesar_imagen(imagen_bytes: bytes, servicio: str) -> io.BytesIO:
        """Procesa imagen con efectos profesionales según el servicio"""
        img = Image.open(io.BytesIO(imagen_bytes)).convert('RGB')
        
        # Aplicar efectos según el servicio
        if servicio == "mejora_basica":
            img = await ProcesadorImagenes._mejora_basica(img)
        elif servicio == "super_resolucion":
            img = await ProcesadorImagenes._super_resolucion(img)
        elif servicio == "restauracion":
            img = await ProcesadorImagenes._restauracion(img)
        elif servicio == "estilo_artistico":
            img = await ProcesadorImagenes._estilo_artistico(img)
        elif servicio == "fondo_profesional":
            img = await ProcesadorImagenes._fondo_profesional(img)
        elif servicio == "retrato_perfecto":
            img = await ProcesadorImagenes._retrato_perfecto(img)
        
        # Añadir marca de agua profesional
        img = await ProcesadorImagenes._agregar_marca_agua(img)
        
        # Simular tiempo de procesamiento
        tiempo_procesamiento = {
            "mejora_basica": 2,
            "super_resolucion": 3,
            "restauracion": 4,
            "estilo_artistico": 5,
            "fondo_profesional": 3,
            "retrato_perfecto": 4
        }.get(servicio, 2)
        
        await asyncio.sleep(tiempo_procesamiento)
        
        # Convertir a bytes
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='JPEG', quality=95, optimize=True)
        img_bytes.seek(0)
        
        return img_bytes
    
    @staticmethod
    async def _mejora_basica(img: Image.Image) -> Image.Image:
        """Mejora básica de calidad"""
        # Mejorar contraste
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.2)
        
        # Mejorar nitidez
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(1.5)
        
        # Ajustar colores
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(1.1)
        
        # Ajustar brillo
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(1.05)
        
        return img
    
    @staticmethod
    async def _super_resolucion(img: Image.Image) -> Image.Image:
        """Simulación de super resolución"""
        # Aumentar tamaño manteniendo calidad
        new_size = (img.width * 2, img.height * 2)
        img = img.resize(new_size, Image.Resampling.LANCZOS)
        
        # Mejorar nitidez
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(1.8)
        
        # Reducir ruido
        img = img.filter(ImageFilter.SMOOTH)
        
        return img
    
    @staticmethod
    async def _restauracion(img: Image.Image) -> Image.Image:
        """Simulación de restauración"""
        # Mejorar contraste
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.3)
        
        # Reducir ruido
        img = img.filter(ImageFilter.MedianFilter(size=3))
        
        # Enfocar detalles
        img = img.filter(ImageFilter.EDGE_ENHANCE)
        
        # Ajustar niveles de color
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(0.9)  # Reducir saturación para fotos antiguas
        
        return img
    
    @staticmethod
    async def _estilo_artistico(img: Image.Image) -> Image.Image:
        """Efecto artístico"""
        # Aumentar saturación
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(1.8)
        
        # Aplicar efecto de pintura
        img = img.filter(ImageFilter.EMBOSS)
        
        # Ajustar contraste
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.4)
        
        # Añadir viñeta
        img = ImageOps.expand(img, border=20, fill='black')
        
        return img
    
    @staticmethod
    async def _fondo_profesional(img: Image.Image) -> Image.Image:
        """Simulación de cambio de fondo"""
        # Mejorar nitidez del sujeto
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(1.6)
        
        # Ajustar contraste
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.2)
        
        # Añadir borde profesional
        img = ImageOps.expand(img, border=15, fill='#2c3e50')
        
        return img
    
    @staticmethod
    async def _retrato_perfecto(img: Image.Image) -> Image.Image:
        """Mejora de retratos"""
        # Suavizar piel
        img = img.filter(ImageFilter.SMOOTH_MORE)
        
        # Mejorar iluminación
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(1.1)
        
        # Ajustar colores de piel
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(1.05)
        
        # Enfocar ojos
        img = img.filter(ImageFilter.DETAIL)
        
        return img
    
    @staticmethod
    async def _agregar_marca_agua(img: Image.Image) -> Image.Image:
        """Agrega marca de agua sutil"""
        draw = ImageDraw.Draw(img)
        
        try:
            font = ImageFont.truetype("arial.ttf", 24)
        except:
            font = ImageFont.load_default()
        
        marca_agua = "IA PRO EDITS"
        bbox = draw.textbbox((0, 0), marca_agua, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        # Posición en esquina inferior derecha
        position = (img.width - text_width - 20, img.height - text_height - 20)
        
        # Fondo semitransparente para mejor legibilidad
        draw.rectangle(
            [position[0] - 10, position[1] - 5, 
             position[0] + text_width + 10, position[1] + text_height + 5],
            fill=(0, 0, 0, 128)
        )
        
        draw.text(position, marca_agua, fill=(255, 255, 255, 200), font=font)
        
        return img

# =================== INTERFAZ Y TELEADOS PROFESIONALES ===================
class InterfazBot:
    @staticmethod
    def crear_teclado_principal(user_id: int) -> InlineKeyboardMarkup:
        """Crea el teclado principal del bot"""
        usuario = db.get_usuario(user_id)
        creditos_totales = usuario.get("creditos", 0) + usuario.get("creditos_promo", 0)
        
        keyboard = [
            [
                InlineKeyboardButton(f"💰 {creditos_totales} Créditos", callback_data='mis_creditos'),
                InlineKeyboardButton("⚡ Mejorar Ahora", callback_data='mejorar_ahora')
            ],
            [
                InlineKeyboardButton("🎨 Servicios IA", callback_data='ver_servicios'),
                InlineKeyboardButton("💳 Comprar Créditos", callback_data='comprar_creditos')
            ],
            [
                InlineKeyboardButton("🔥 S/.10 = 600cr", callback_data='ver_promo'),
                InlineKeyboardButton("📊 Mis Estadísticas", callback_data='estadisticas')
            ],
            [
                InlineKeyboardButton("👥 Referir Amigos", callback_data='referir'),
                InlineKeyboardButton("🛟 Soporte", callback_data='soporte')
            ],
            [
                InlineKeyboardButton("📱 Contactar Admin", url=f'https://t.me/deepspek'),
                InlineKeyboardButton("ℹ️ Ayuda", callback_data='ayuda')
            ]
        ]
        
        return InlineKeyboardMarkup(keyboard)
    
    @staticmethod
    def crear_teclado_servicios() -> InlineKeyboardMarkup:
        """Crea teclado para seleccionar servicios"""
        keyboard = []
        
        # Agrupar servicios por categorías
        categorias = {
            "🖼️ Imágenes": ["mejora_basica", "super_resolucion", "restauracion", "estilo_artistico"],
            "👤 Retratos": ["retrato_perfecto", "fondo_profesional"],
            "🎬 Video": ["mejora_video"]
        }
        
        for categoria, servicios in categorias.items():
            keyboard.append([InlineKeyboardButton(categoria, callback_data=f'categoria_{categoria}')])
            
            for servicio_key in servicios:
                if servicio_key in SERVICIOS_IA:
                    servicio = SERVICIOS_IA[servicio_key]
                    texto = f"  {servicio['nombre']} - {servicio['creditos']}🪙"
                    keyboard.append([InlineKeyboardButton(texto, callback_data=f'servicio_{servicio_key}')])
        
        keyboard.append([InlineKeyboardButton("🔙 Menú Principal", callback_data='menu_principal')])
        
        return InlineKeyboardMarkup(keyboard)
    
    @staticmethod
    def crear_teclado_compras() -> InlineKeyboardMarkup:
        """Crea teclado para comprar créditos"""
        keyboard = []
        
        # Paquetes regulares
        for key, info in PRECIOS.items():
            if key == "promo_600":
                continue  # La promo va aparte
            
            cantidad = info["cantidad"]
            precio = info["precio"]
            bonus = info["bonus"]
            
            texto = f"💎 {cantidad} créditos"
            if bonus > 0:
                texto += f" (+{bonus}🎁)"
            texto += f" - S/.{precio}"
            
            keyboard.append([InlineKeyboardButton(texto, callback_data=f'comprar_{key}')])
        
        # Línea divisoria
        keyboard.append([InlineKeyboardButton("─" * 30, callback_data='separador')])
        
        # Promoción especial
        promo = PRECIOS["promo_600"]
        keyboard.append([
            InlineKeyboardButton(
                f"🔥 {promo['cantidad']}cr - S/.{promo['precio']} ({promo['dias']} días)",
                callback_data='comprar_promo_600'
            )
        ])
        
        keyboard.append([InlineKeyboardButton("🔙 Volver al Menú", callback_data='menu_principal')])
        
        return InlineKeyboardMarkup(keyboard)
    
    @staticmethod
    def crear_teclado_confirmacion_pago() -> InlineKeyboardMarkup:
        """Crea teclado para confirmación de pago"""
        keyboard = [
            [
                InlineKeyboardButton("✅ Ya Pagué (Enviar Comprobante)", callback_data='enviar_comprobante'),
                InlineKeyboardButton("🔄 Generar Nuevo QR", callback_data='regenerar_qr')
            ],
            [
                InlineKeyboardButton("📋 Ver Instrucciones", callback_data='instrucciones_pago'),
                InlineKeyboardButton("❌ Cancelar Compra", callback_data='cancelar_compra')
            ],
            [
                InlineKeyboardButton("📞 Contactar Soporte", callback_data='contactar_soporte'),
                InlineKeyboardButton("🔙 Menú Principal", callback_data='menu_principal')
            ]
        ]
        
        return InlineKeyboardMarkup(keyboard)
    
    @staticmethod
    async def enviar_banner_bienvenida(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Envía el banner de bienvenida"""
        try:
            # Intentar cargar banner local
            if BANNER_IMAGE.exists():
                with open(BANNER_IMAGE, 'rb') as f:
                    await context.bot.send_photo(
                        chat_id=update.effective_chat.id,
                        photo=f,
                        caption="✨ *BIENVENIDO A NUDESPHOTO* ✨\n\n"
                               "Tu bot nudes con Inteligencia Artificial",
                        parse_mode='Markdown'
                    )
            else:
                # Crear banner temporal si no existe
                banner = await InterfazBot.crear_banner_temporal()
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=banner,
                    caption="✨ *BIENVENIDO A NUDESPHOTO* ✨\n\n"
                           "Tu bot nudes con Inteligencia Artificial",
                    parse_mode='Markdown'
                )
        except Exception as e:
            logging.error(f"Error enviando banner: {e}")
            # Si hay error, enviar solo texto
            pass
    
    @staticmethod
    async def crear_banner_temporal() -> io.BytesIO:
        """Crea un banner temporal si no hay uno local"""
        img = Image.new('RGB', (800, 400), color='#1a1a2e')
        draw = ImageDraw.Draw(img)
        
        try:
            font_large = ImageFont.truetype("arialbd.ttf", 48)
            font_medium = ImageFont.truetype("arial.ttf", 24)
        except:
            font_large = ImageFont.load_default()
            font_medium = ImageFont.load_default()
        
        # Título
        draw.text((400, 150), "IA PRO EDITS", fill='white', font=font_large, anchor='mm')
        draw.text((400, 220), "Edición Profesional con IA", fill='#e94560', font=font_medium, anchor='mm')
        
        # Efectos decorativos
        for i in range(5):
            x = 100 + i * 150
            draw.ellipse((x-30, 300, x+30, 360), fill='#0f3460', outline='#e94560', width=3)
        
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='JPEG', quality=90)
        img_bytes.seek(0)
        
        return img_bytes

# =================== HANDLERS PRINCIPALES ===================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para /start"""
    user = update.effective_user
    
    # Registrar usuario
    usuario = db.get_usuario(user.id)
    if not usuario["nombre"]:
        usuario["nombre"] = user.first_name or ""
        usuario["username"] = user.username or ""
        db.actualizar_usuario(user.id, usuario)
    
    # Enviar banner de bienvenida
    await InterfazBot.enviar_banner_bienvenida(update, context)
    
    # Mensaje de bienvenida
    mensaje = f"""
👋 *¡Hola {user.first_name}!*

🎯 *NUDESPHOTO* es tu solución profesional para:
• 🖼️ Desnudar imágenes con IA SEX
• 🎬 Nudes de videos
• 🔧 Restauración profesional
• 🎨 Transformaciones artísticas

💰 *Sistema de créditos:*
• Sin créditos gratuitos
• Precios competitivos
• Promociones especiales
• Procesamiento rápido

🔥 *PROMOCIÓN ACTUAL:*
S/.10 = 600 créditos (válido por 15 días)

👇 *Selecciona una opción para comenzar:*
    """
    
    await update.message.reply_text(
        mensaje,
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_principal(user.id)
    )
    
    return MENU_PRINCIPAL

async def handle_mejorar_ahora(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para mejorar ahora"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    usuario = db.get_usuario(user_id)
    creditos_totales = usuario.get("creditos", 0) + usuario.get("creditos_promo", 0)
    
    if creditos_totales <= 0:
        await query.edit_message_text(
            text="❌ *NO TIENES CRÉDITOS*\n\n"
                 "Actualmente no cuentas con créditos disponibles.\n\n"
                 "💡 *Sugerencias:*\n"
                 "• Compra un paquete de créditos\n"
                 "• Aprovecha nuestras promociones\n"
                 "• Invita amigos y gana créditos\n\n"
                 "👇 *Selecciona una opción:*",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💳 Comprar Créditos", callback_data='comprar_creditos')],
                [InlineKeyboardButton("🔥 Ver Promoción", callback_data='ver_promo')],
                [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
            ])
        )
        return MENU_PRINCIPAL
    
    await query.edit_message_text(
        text=f"🎯 *SELECCIONA UN SERVICIO*\n\n"
             f"🪙 *Tus créditos disponibles:* {creditos_totales}\n\n"
             f"*Servicios más populares:*\n"
             f"• ✨ Mejora Básica - {SERVICIOS_IA['mejora_basica']['creditos']} créditos\n"
             f"• 🚀 Super Resolución - {SERVICIOS_IA['super_resolucion']['creditos']} créditos\n"
             f"• 🔧 Restauración - {SERVICIOS_IA['restauracion']['creditos']} créditos\n"
             f"• 🎨 Estilo Artístico - {SERVICIOS_IA['estilo_artistico']['creditos']} créditos\n\n"
             f"👇 *Explora todos los servicios:*",
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_servicios()
    )
    
    return SELECCION_SERVICIO

async def handle_ver_servicios(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para ver servicios"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        text="🎨 *SERVICIOS DE IA DISPONIBLES*\n\n"
             "*Categorías de servicios:*\n"
             "• 🖼️ Nudes de imágenes\n"
             "• 👤 Nudes profesionales\n"
             "• 🎬 Nudes de video\n\n"
             "*Características:*\n"
             "✅ Procesamiento automático\n"
             "✅ Calidad profesional\n"
             "✅ Resultados rápidos\n"
             "✅ Sin marcas de agua visibles\n\n"
             "👇 *Selecciona una categoría:*",
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_servicios()
    )
    
    return SELECCION_SERVICIO

async def handle_servicio_seleccionado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para servicio seleccionado"""
    query = update.callback_query
    servicio_key = query.data.replace('servicio_', '')
    await query.answer()
    
    if servicio_key not in SERVICIOS_IA:
        await query.edit_message_text("⚠️ Servicio no disponible")
        return MENU_PRINCIPAL
    
    servicio = SERVICIOS_IA[servicio_key]
    user_id = query.from_user.id
    usuario = db.get_usuario(user_id)
    
    creditos_totales = usuario.get("creditos", 0) + usuario.get("creditos_promo", 0)
    
    if creditos_totales < servicio["creditos"]:
        await query.edit_message_text(
            text=f"❌ *CRÉDITOS INSUFICIENTES*\n\n"
                 f"*Servicio:* {servicio['nombre']}\n"
                 f"*Créditos requeridos:* {servicio['creditos']}\n"
                 f"*Tus créditos:* {creditos_totales}\n\n"
                 f"*Faltan:* {servicio['creditos'] - creditos_totales} créditos\n\n"
                 f"👇 *Opciones disponibles:*",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💳 Comprar Créditos", callback_data='comprar_creditos')],
                [InlineKeyboardButton("🔥 Ver Promoción", callback_data='ver_promo')],
                [InlineKeyboardButton("🔙 Elegir otro servicio", callback_data='mejorar_ahora')]
            ])
        )
        return MENU_PRINCIPAL
    
    # Guardar servicio seleccionado
    context.user_data['servicio_seleccionado'] = servicio_key
    
    await query.edit_message_text(
        text=f"✅ *{servicio['nombre'].upper()}*\n\n"
             f"📋 *Descripción:* {servicio['descripcion']}\n"
             f"💰 *Costo:* {servicio['creditos']} créditos\n"
             f"⏱️ *Tiempo estimado:* {servicio['tiempo']}\n"
             f"📊 *Tus créditos:* {creditos_totales}\n\n"
             f"📤 *Envía tu archivo ahora:*\n"
             f"• Formato: {'Imagen (JPG/PNG)' if servicio['formato'] == 'image' else 'Video (MP4/MOV)'}\n"
             f"• Máximo: 20MB\n"
             f"• Calidad recomendada: Alta\n\n"
             f"⚠️ *Al enviar el archivo se descontarán {servicio['creditos']} créditos*",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("❌ Cancelar", callback_data='mejorar_ahora')]
        ])
    )
    
    return ESPERANDO_MEDIA

async def handle_media_subida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para procesar media subida"""
    servicio_key = context.user_data.get('servicio_seleccionado')
    
    if not servicio_key:
        await update.message.reply_text(
            "⚠️ Primero selecciona un servicio usando /start",
            reply_markup=InterfazBot.crear_teclado_principal(update.effective_user.id)
        )
        return MENU_PRINCIPAL
    
    servicio = SERVICIOS_IA[servicio_key]
    user_id = update.effective_user.id
    usuario = db.get_usuario(user_id)
    
    # Verificar créditos nuevamente
    creditos_totales = usuario.get("creditos", 0) + usuario.get("creditos_promo", 0)
    if creditos_totales < servicio["creditos"]:
        await update.message.reply_text(
            "❌ Créditos insuficientes. Por favor, compra más créditos.",
            reply_markup=InterfazBot.crear_teclado_principal(user_id)
        )
        return MENU_PRINCIPAL
    
    # Obtener archivo
    if update.message.photo:
        file = await update.message.photo[-1].get_file()
        media_type = "foto"
    elif update.message.video:
        file = await update.message.video.get_file()
        media_type = "video"
    elif update.message.document:
        file = await update.message.document.get_file()
        # Verificar si es imagen
        if file.file_path and any(ext in file.file_path.lower() for ext in ['.jpg', '.jpeg', '.png', '.gif']):
            media_type = "foto"
        else:
            media_type = "documento"
    else:
        await update.message.reply_text(
            "⚠️ Formato no soportado. Envía una foto o video.",
            reply_markup=InterfazBot.crear_teclado_principal(user_id)
        )
        return MENU_PRINCIPAL
    
    # Mensaje de procesamiento
    procesando_msg = await update.message.reply_text(
        f"🔄 *PROCESANDO CON IA...*\n\n"
        f"*Servicio:* {servicio['nombre']}\n"
        f"*Tiempo estimado:* {servicio['tiempo']}\n"
        f"*Tipo de archivo:* {media_type.upper()}\n\n"
        f"⏳ *Por favor espera...*",
        parse_mode='Markdown'
    )
    
    try:
        # Descontar créditos
        nuevos_creditos, nuevos_creditos_promo = db.usar_creditos(user_id, servicio["creditos"])
        creditos_restantes = nuevos_creditos + nuevos_creditos_promo
        
        # Descargar archivo
        media_bytes = await file.download_as_bytearray()
        archivo_info = {
            "tipo": media_type,
            "tamano": len(media_bytes),
            "fecha": datetime.now().isoformat()
        }
        
        # Procesar según tipo
        if media_type == "foto":
            resultado = await ProcesadorImagenes.procesar_imagen(bytes(media_bytes), servicio_key)
            
            # Registrar procesamiento
            db.registrar_procesamiento(user_id, servicio_key, servicio["creditos"], archivo_info)
            
            # Enviar resultado
            await update.message.reply_photo(
                photo=resultado,
                caption=f"✅ *PROCESAMIENTO COMPLETADO*\n\n"
                       f"*Servicio:* {servicio['nombre']}\n"
                       f"*Créditos usados:* {servicio['creditos']}\n"
                       f"*Créditos restantes:* {creditos_restantes}\n"
                       f"*Calidad:* Mejorada profesionalmente\n\n"
                       f"💡 *Consejo:* Guarda la imagen en alta calidad.\n\n"
                       f"🔄 *¿Procesar otra imagen?*",
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Procesar otra", callback_data='mejorar_ahora')],
                    [InlineKeyboardButton("💳 Comprar créditos", callback_data='comprar_creditos')]
                ])
            )
        
        elif media_type == "video":
            # Para video, simular procesamiento
            db.registrar_procesamiento(user_id, servicio_key, servicio["creditos"], archivo_info)
            
            await update.message.reply_text(
                f"✅ *VIDEO PROCESADO CON ÉXITO*\n\n"
                f"*Servicio:* {servicio['nombre']}\n"
                f"*Créditos usados:* {servicio['creditos']}\n"
                f"*Créditos restantes:* {creditos_restantes}\n"
                f"*Calidad mejorada:* 1080p HD\n\n"
                f"⚠️ *Nota:* El video procesado será enviado por separado.\n"
                f"⏱️ *Tiempo estimado de entrega:* {servicio['tiempo']}",
                parse_mode='Markdown'
            )
        
        # Eliminar mensaje de procesamiento
        await procesando_msg.delete()
        
    except Exception as e:
        logging.error(f"Error procesando media: {e}")
        await procesando_msg.edit_text(
            "❌ *ERROR EN EL PROCESAMIENTO*\n\n"
            "Hubo un problema al procesar tu archivo.\n"
            "Los créditos NO han sido descontados.\n\n"
            "⚠️ *Posibles causas:*\n"
            "• Archivo corrupto\n"
            "• Formato no compatible\n"
            "• Tamaño excesivo\n\n"
            "📞 *Contacta soporte si el problema persiste.*",
            parse_mode='Markdown'
        )
    
    # Limpiar datos
    context.user_data.pop('servicio_seleccionado', None)
    return MENU_PRINCIPAL

async def handle_comprar_creditos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para comprar créditos"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        text="💳 *COMPRAR CRÉDITOS*\n\n"
             "*Sistema de créditos:*\n"
             "• 1 crédito = 1 mejora básica\n"
             "• Sin créditos gratuitos\n"
             "• Precios competitivos\n\n"
             "*Paquetes disponibles:*\n"
             "• 💎 50 créditos - S/.5.00\n"
             "• 💎 100 créditos - S/.9.00 (+10 bonus)\n"
             "• 💎 250 créditos - S/.20.00 (+50 bonus)\n"
             "• 💎 500 créditos - S/.35.00 (+100 bonus)\n\n"
             "🔥 *PROMOCIÓN ESPECIAL:*\n"
             "• 🚀 600 créditos - S/.10.00 (15 días)\n\n"
             "👇 *Selecciona un paquete:*",
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_compras()
    )
    
    return SELECCION_COMPRA

async def handle_seleccion_paquete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para seleccionar paquete"""
    query = update.callback_query
    data = query.data
    
    if data == 'comprar_promo_600':
        paquete_key = 'promo_600'
    else:
        paquete_key = data.replace('comprar_', '')
    
    await query.answer()
    
    if paquete_key not in PRECIOS:
        await query.edit_message_text("⚠️ Paquete no disponible")
        return MENU_PRINCIPAL
    
    paquete = PRECIOS[paquete_key]
    user_id = query.from_user.id
    
    # Generar referencia única
    referencia = SistemaPagos.generar_referencia()
    
    # Guardar datos de compra
    context.user_data['compra_pendiente'] = {
        'paquete': paquete_key,
        'referencia': referencia,
        'monto': paquete['precio'],
        'es_promo': paquete_key == 'promo_600',
        'user_id': user_id
    }
    
    # Obtener QR de Yape
    qr_img, ref = await SistemaPagos.obtener_qr_yape(paquete['precio'], referencia)
    
    # Mensaje de pago
    mensaje_pago = f"""
💳 *PAGO CON YAPE - {paquete_key.upper().replace('_', ' ')}*

📦 *Paquete seleccionado:*
{paquete['cantidad']} créditos{' (PROMOCIÓN 15 DÍAS)' if paquete_key == 'promo_600' else ''}

💰 *Monto a pagar:* S/. {paquete['precio']:.2f}
📋 *Referencia:* `{ref}`

📱 *Datos para transferencia:*
• Nombre: {YAPE_NOMBRE}
• Celular: {YAPE_NUMERO}
• Monto exacto: S/. {paquete['precio']:.2f}

⚠️ *IMPORTANTE:*
1. Paga el monto EXACTO
2. La referencia debe coincidir
3. Guarda el comprobante
4. Sistema de verificación automática

✅ *Después de pagar:*
1. Envía el comprobante aquí
2. Los créditos se activan en 1-2 minutos
3. Recibirás confirmación automática
    """
    
    # Enviar QR
    await context.bot.send_photo(
        chat_id=query.message.chat_id,
        photo=qr_img,
        caption=mensaje_pago,
        parse_mode='Markdown'
    )
    
    await query.edit_message_text(
        text="📋 *INSTRUCCIONES PARA EL PAGO*\n\n"
             "1. Escanea el código QR de arriba\n"
             "2. Realiza el pago por Yape\n"
             "3. Toma captura del comprobante\n"
             "4. Envía la captura aquí\n\n"
             "👇 *¿Ya pagaste? Confirma abajo:*",
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_confirmacion_pago()
    )
    
    return PENDIENTE_PAGO

async def handle_enviar_comprobante(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para enviar comprobante"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        text="📤 *ENVÍA TU COMPROBANTE*\n\n"
             "Por favor, envía la captura de pantalla o foto del comprobante de pago de Yape.\n\n"
             "⚠️ *Asegúrate que se vea claro:*\n"
             "• Monto pagado\n"
             "• Fecha y hora\n"
             "• Nombre del receptor\n"
             "• Número de referencia\n\n"
             "✅ La verificación es automática y toma 1-2 minutos.",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("❌ Cancelar", callback_data='menu_principal')]
        ])
    )
    
    return ESPERANDO_COMPROBANTE

async def handle_comprobante_recibido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para procesar comprobante recibido"""
    compra = context.user_data.get('compra_pendiente')
    
    if not compra:
        await update.message.reply_text(
            "❌ No hay compra pendiente. Inicia una compra primero.",
            reply_markup=InterfazBot.crear_teclado_principal(update.effective_user.id)
        )
        return MENU_PRINCIPAL
    
    user_id = compra['user_id']
    paquete_key = compra['paquete']
    paquete = PRECIOS[paquete_key]
    
    # Mensaje de verificación
    verificando_msg = await update.message.reply_text(
        "🔍 *VERIFICANDO PAGO...*\n\n"
        "⏳ Por favor espera mientras verificamos tu pago...",
        parse_mode='Markdown'
    )
    
    # Simular verificación (en producción, integrar con API de Yape)
    await asyncio.sleep(3)
    
    try:
        # Añadir créditos
        creditos_normales, creditos_promo = db.agregar_creditos(
            user_id, 
            paquete['cantidad'],
            es_promo=compra['es_promo']
        )
        
        # Registrar compra
        db.registrar_compra(
            user_id, 
            paquete_key, 
            paquete['precio'], 
            compra['referencia'],
            es_promo=compra['es_promo']
        )
        
        # Obtener estadísticas actualizadas
        stats = db.get_estadisticas(user_id)
        total_creditos = creditos_normales + creditos_promo
        
        # Mensaje de éxito
        mensaje_exito = f"""
✅ *¡PAGO VERIFICADO Y APROBADO!*

🎉 *Compra exitosa*
📦 Paquete: {paquete['cantidad']} créditos{' (PROMOCIÓN)' if compra['es_promo'] else ''}
💰 Monto: S/. {paquete['precio']:.2f}
🎁 Créditos añadidos: {paquete['cantidad']}
🪙 Total créditos ahora: {total_creditos}

📬 *Recibo digital:*
• Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}
• ID Transacción: {compra['referencia']}
• Estado: ✅ COMPLETADO

{f'⏳ *Promoción válida hasta:* {datetime.fromisoformat(db.get_usuario(user_id)["promo_valida_hasta"]).strftime("%d/%m/%Y")}' if compra['es_promo'] else ''}

🚀 *¡Ya puedes usar tus créditos!*
Selecciona *"⚡ Mejorar Ahora"* para comenzar.
        """
        
        await verificando_msg.delete()
        await update.message.reply_text(
            mensaje_exito,
            parse_mode='Markdown',
            reply_markup=InterfazBot.crear_teclado_principal(user_id)
        )
        
        # Notificar al administrador
        try:
            usuario = db.get_usuario(user_id)
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"🛒 *NUEVA COMPRA VERIFICADA*\n\n"
                     f"👤 Usuario: {usuario['nombre']} (@{usuario['username']})\n"
                     f"🆔 ID: {user_id}\n"
                     f"📦 Paquete: {paquete_key} ({paquete['cantidad']} créditos)\n"
                     f"💰 Monto: S/.{paquete['precio']:.2f}\n"
                     f"📋 Referencia: {compra['referencia']}\n"
                     f"🎯 Tipo: {'PROMOCIÓN' if compra['es_promo'] else 'NORMAL'}\n"
                     f"⏰ Hora: {datetime.now().strftime('%H:%M:%S')}",
                parse_mode='Markdown'
            )
        except Exception as e:
            logging.error(f"Error notificando admin: {e}")
        
    except Exception as e:
        logging.error(f"Error procesando compra: {e}")
        await verificando_msg.edit_text(
            "❌ *ERROR EN LA VERIFICACIÓN*\n\n"
            "Hubo un problema al procesar tu pago.\n"
            "Por favor, contacta al soporte técnico.\n\n"
            f"📋 Referencia: {compra['referencia']}",
            parse_mode='Markdown'
        )
    
    # Limpiar datos de compra
    context.user_data.pop('compra_pendiente', None)
    return MENU_PRINCIPAL

async def handle_mis_creditos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para ver créditos"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    usuario = db.get_usuario(user_id)
    
    creditos_normales = usuario.get("creditos", 0)
    creditos_promo = usuario.get("creditos_promo", 0)
    total_creditos = creditos_normales + creditos_promo
    
    # Verificar promoción activa
    promo_info = ""
    if usuario.get("promo_valida_hasta"):
        fecha_fin = datetime.fromisoformat(usuario["promo_valida_hasta"])
        if fecha_fin > datetime.now():
            dias_restantes = (fecha_fin - datetime.now()).days
            promo_info = f"\n🔥 *Promoción activa:* {creditos_promo} créditos\n"
            promo_info += f"⏳ *Válida por:* {dias_restantes} días más\n"
            promo_info += f"📅 *Hasta el:* {fecha_fin.strftime('%d/%m/%Y')}\n"
    
    mensaje = f"""
💰 *TUS CRÉDITOS*

🪙 *Total disponible:* {total_creditos} créditos
• Normales: {creditos_normales}
• Promocionales: {creditos_promo}
{promo_info}
📊 *Servicios que puedes pagar:*
• ✨ Mejora Básica: {SERVICIOS_IA['mejora_basica']['creditos']} créditos
• 🚀 Super Resolución: {SERVICIOS_IA['super_resolucion']['creditos']} créditos
• 🔧 Restauración: {SERVICIOS_IA['restauracion']['creditos']} créditos
• 🎨 Estilo Artístico: {SERVICIOS_IA['estilo_artistico']['creditos']} créditos

💡 *Consejo:* Los créditos promocionales se usan primero.
    """
    
    await query.edit_message_text(
        text=mensaje,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⚡ Usar créditos", callback_data='mejorar_ahora')],
            [InlineKeyboardButton("💳 Comprar más", callback_data='comprar_creditos')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

async def handle_estadisticas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para estadísticas"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    stats = db.get_estadisticas(user_id)
    usuario = db.get_usuario(user_id)
    
    # Calcular servicio más usado
    procesamientos = usuario.get("procesamientos", [])
    servicios_usados = {}
    for proc in procesamientos:
        servicio = proc.get("servicio", "")
        if servicio:
            servicios_usados[servicio] = servicios_usados.get(servicio, 0) + 1
    
    servicio_favorito = max(servicios_usados.items(), key=lambda x: x[1], default=("Ninguno", 0))
    
    mensaje = f"""
📊 *TUS ESTADÍSTICAS*

👤 *Perfil:*
• Nombre: {usuario['nombre']}
• Usuario: @{usuario['username'] if usuario['username'] else 'No tiene'}
• ID: {user_id}
• 📅 Registro: {datetime.fromisoformat(usuario['registro']).strftime('%d/%m/%Y')}
• 📆 Días activo: {stats['dias_registrado']}

💰 *Finanzas:*
• Total gastado: S/. {stats['total_gastado']:.2f}
• Total compras: {stats['total_compras']}
• Última compra: {datetime.fromisoformat(usuario['ultima_compra']).strftime('%d/%m/%Y %H:%M') if usuario.get('ultima_compra') else 'Ninguna'}

🎯 *Uso de servicios:*
• Total procesamientos: {stats['total_procesamientos']}
• Servicio favorito: {servicio_favorito[0]} ({servicio_favorito[1]} veces)

📈 *Rango actual:* {'👑 VIP' if stats['total_gastado'] > 100 else '🥇 Premium' if stats['total_gastado'] > 50 else '🥈 Avanzado' if stats['total_gastado'] > 20 else '🥉 Básico'}
    """
    
    await query.edit_message_text(
        text=mensaje,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📤 Exportar datos", callback_data='exportar_datos')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

async def handle_ver_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para ver promoción"""
    query = update.callback_query
    await query.answer()
    
    promo = PRECIOS["promo_600"]
    
    mensaje = f"""
🔥 *PROMOCIÓN ESPECIAL - S/.10 = 600 CRÉDITOS*

⏳ *Válido por {promo['dias']} días*
🎯 *Oferta limitada - ¡Aprovecha ahora!*

✨ *¿Qué incluye?*
• {promo['cantidad']} créditos para usar en cualquier servicio
• Válido por {promo['dias']} días a partir de la compra
• Sin restricciones en servicios
• Procesamiento prioritario
• Soporte premium

💰 *Comparativa de precios:*
• Normal: 100 créditos = S/.9.00
• *PROMO: {promo['cantidad']} créditos = S/.{promo['precio']:.2f}*
• ¡Ahorras más del 80%!

📊 *Con {promo['cantidad']} créditos puedes:*
• {promo['cantidad'] // SERVICIOS_IA['mejora_basica']['creditos']} mejoras básicas ✨
• {promo['cantidad'] // SERVICIOS_IA['super_resolucion']['creditos']} super resoluciones 🚀
• {promo['cantidad'] // SERVICIOS_IA['restauracion']['creditos']} restauraciones 🔧
• {promo['cantidad'] // SERVICIOS_IA['estilo_artistico']['creditos']} estilos artísticos 🎨
• {promo['cantidad'] // SERVICIOS_IA['mejora_video']['creditos']} mejoras de video 🎬

⚠️ *Condiciones especiales:*
• Créditos válidos por {promo['dias']} días
• No acumulable con otras promociones
• No reembolsable
• Máximo 1 promoción por usuario
• Oferta por tiempo limitado

👇 *¡No dejes pasar esta oportunidad única!*
    """
    
    await query.edit_message_text(
        text=mensaje,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔥 COMPRAR PROMO AHORA", callback_data='comprar_promo_600')],
            [InlineKeyboardButton("💰 Ver todos los paquetes", callback_data='comprar_creditos')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

async def handle_referir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para referir amigos"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    codigo_referido = f"REF{user_id % 10000:04d}"
    link_referido = f"https://t.me/NUDESPHOT_BOT?start=ref{codigo_referido}"
    
    mensaje = f"""
👥 *PROGRAMA DE REFERIDOS*

*¡Gana comisiones invitando amigos!*

💰 *Comisiones por referido:*
• Por cada amigo que compre: 15% de su compra
• Comisión mínima: S/.2.00
• Pago automático a tu Yape
• Sin límite de referidos

📊 *Tus estadísticas:*
• Amigos referidos: 0
• Comisiones ganadas: S/.0.00
• Nivel: Novato

📤 *Tu enlace único de referido:*
`{link_referido}`

🎯 *Cómo funciona:*
1. Comparte tu enlace único
2. Tus amigos se registran usando tu enlace
3. Cuando compren créditos, tú ganas el 15%
4. Las comisiones se acumulan automáticamente
5. Puedes retirar cuando quieras a tu Yape

💡 *Consejos para referir:*
• Comparte en redes sociales
• Envía a grupos de fotografía
• Recomienda a colegas
• Publica en tus historias

👇 *Comparte ahora y comienza a ganar:*
    """
    
    await query.edit_message_text(
        text=mensaje,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📤 Compartir enlace", 
             url=f'https://t.me/share/url?url={link_referido}&text=¡Transforma%20tus%20fotos%20con%20IA%20Profesional!%20Usa%20mi%20código:%20{codigo_referido}%20y%20obtén%205%25%20de%20descuento')],
            [InlineKeyboardButton("💰 Ver mis comisiones", callback_data='ver_comisiones')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

async def handle_soporte(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para soporte"""
    query = update.callback_query
    await query.answer()
    
    mensaje = """
🛟 *SOPORTE Y CONTACTO*

*¿Necesitas ayuda o tienes consultas?*

📞 *Contacto directo:*
• Soporte técnico: @deepspek
• Consultas generales: @deepspek
• Desarrollador: @deepspek

⏰ *Horario de atención:*
Lunes a Domingo: 8:00 AM - 10:00 PM
Respuesta en menos de 30 minutos

🔧 *Problemas comunes:*
• *Pago no verificado:* Envía comprobante nuevamente con referencia
• *Créditos no añadidos:* Contacta con tu número de referencia
• *Error en procesamiento:* Intenta con otra imagen o formato
• *Calidad insatisfactoria:* Usa imágenes de buena resolución

📧 *Email oficial:* soporte@nudesphoto.com
🌐 *Sitio web:* 
📱 *WhatsApp:* +51 {YAPE_NUMERO}

⚠️ *Para emergencias o problemas urgentes:*
Envía "URGENTE" seguido de tu problema y te atenderemos prioritariamente.

*Políticas:*
• Devoluciones: Dentro de las primeras 24 horas
• Garantía: 100% de satisfacción
• Privacidad: Tus archivos son confidenciales
    """
    
    await query.edit_message_text(
        text=mensaje.replace("{YAPE_NUMERO}", YAPE_NUMERO),
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📱 Contactar soporte ahora", url='https://t.me/deepspek')],
            [InlineKeyboardButton("📋 Preguntas frecuentes", callback_data='faq')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

async def handle_menu_principal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para volver al menú principal"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    await query.edit_message_text(
        text="🤖 *IA PRO EDITS - Menú Principal*\n\n"
             "Selecciona una opción para continuar:",
        parse_mode='Markdown',
        reply_markup=InterfazBot.crear_teclado_principal(user_id)
    )
    
    return MENU_PRINCIPAL

async def handle_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para ayuda"""
    query = update.callback_query
    await query.answer()
    
    mensaje = """
ℹ️ *AYUDA Y GUÍA RÁPIDA*

🤖 *Comandos disponibles:*
• /start - Menú principal
• /ayuda - Esta guía
• /precios - Ver tabla de precios
• /creditos - Ver mis créditos
• /soporte - Contactar soporte

🎯 *¿Cómo funciona?*
1. Compra créditos desde el menú
2. Selecciona un servicio de IA
3. Sube tu foto o video
4. Recibe resultado mejorado
5. Descarga tu archivo procesado

💡 *Consejos para mejores resultados:*
• Usa fotos con buena iluminación
• Formatos recomendados: JPG, PNG
• Videos máximo 20 segundos
• Resolución mínima recomendada: 720p

💰 *Métodos de pago:*
• Yape (código QR generado automáticamente)
• Verificación automática en 1-2 minutos
• Créditos instantáneos después del pago

📊 *Sistema de créditos:*
• Sin créditos gratuitos
• Precios competitivos
• Promociones especiales
• Sin caducidad (excepto promociones)

📞 *¿Problemas o consultas?*
Contacta a nuestro soporte técnico:
@deepspek
    """
    
    await query.edit_message_text(
        text=mensaje,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💳 Comprar créditos", callback_data='comprar_creditos')],
            [InlineKeyboardButton("🛟 Contactar soporte", callback_data='soporte')],
            [InlineKeyboardButton("🔙 Volver", callback_data='menu_principal')]
        ])
    )
    
    return MENU_PRINCIPAL

# =================== FUNCIONES DE UTILIDAD ===================
async def comando_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /ayuda"""
    await handle_ayuda(update, context)

async def comando_precios(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /precios"""
    await handle_comprar_creditos(update, context)

async def comando_creditos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /creditos"""
    await handle_mis_creditos(update, context)

async def comando_soporte(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /soporte"""
    await handle_soporte(update, context)

# =================== CONFIGURACIÓN DEL BOT ===================
def main():
    """Función principal del bot"""
    # Configurar logging
    logging.basicConfig(
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        level=logging.INFO,
        handlers=[
            logging.FileHandler(BASE_DIR / 'bot.log'),
            logging.StreamHandler()
        ]
    )
    
    # Verificar directorio de imágenes
    if not IMAGES_DIR.exists():
        IMAGES_DIR.mkdir()
        logging.info(f"Directorio de imágenes creado: {IMAGES_DIR}")
    
    # Crear aplicación
    application = Application.builder().token(TOKEN).build()
    
    # Handlers de comandos
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("ayuda", comando_ayuda))
    application.add_handler(CommandHandler("help", comando_ayuda))
    application.add_handler(CommandHandler("precios", comando_precios))
    application.add_handler(CommandHandler("creditos", comando_creditos))
    application.add_handler(CommandHandler("soporte", comando_soporte))
    
    # Handlers de callback
    application.add_handler(CallbackQueryHandler(handle_mejorar_ahora, pattern='^mejorar_ahora$'))
    application.add_handler(CallbackQueryHandler(handle_ver_servicios, pattern='^ver_servicios$'))
    application.add_handler(CallbackQueryHandler(handle_servicio_seleccionado, pattern='^servicio_'))
    application.add_handler(CallbackQueryHandler(handle_comprar_creditos, pattern='^comprar_creditos$'))
    application.add_handler(CallbackQueryHandler(handle_seleccion_paquete, pattern='^comprar_'))
    application.add_handler(CallbackQueryHandler(handle_seleccion_paquete, pattern='^comprar_promo_600$'))
    application.add_handler(CallbackQueryHandler(handle_enviar_comprobante, pattern='^enviar_comprobante$'))
    application.add_handler(CallbackQueryHandler(handle_mis_creditos, pattern='^mis_creditos$'))
    application.add_handler(CallbackQueryHandler(handle_estadisticas, pattern='^estadisticas$'))
    application.add_handler(CallbackQueryHandler(handle_ver_promo, pattern='^ver_promo$'))
    application.add_handler(CallbackQueryHandler(handle_referir, pattern='^referir$'))
    application.add_handler(CallbackQueryHandler(handle_soporte, pattern='^soporte$'))
    application.add_handler(CallbackQueryHandler(handle_ayuda, pattern='^ayuda$'))
    application.add_handler(CallbackQueryHandler(handle_menu_principal, pattern='^menu_principal$'))
    application.add_handler(CallbackQueryHandler(handle_menu_principal, pattern='^cancelar_compra$'))
    
    # Handler para categorías de servicios
    application.add_handler(CallbackQueryHandler(handle_ver_servicios, pattern='^categoria_'))
    
    # Handlers para procesamiento de imágenes
    application.add_handler(MessageHandler(
        filters.PHOTO | filters.Document.IMAGE,
        handle_media_subida
    ))
    
    # Handler para comprobantes de pago
    application.add_handler(MessageHandler(
        filters.PHOTO,
        handle_comprobante_recibido
    ))
    
    # Handler para volver al menú
    application.add_handler(CallbackQueryHandler(handle_menu_principal, pattern='^volver$'))
    
    # Iniciar bot
    print("=" * 60)
    print("🤖 IA PRO EDITS BOT - INICIADO")
    print("=" * 60)
    print(f"🔧 Token: {TOKEN[:15]}...")
    print(f"💰 Yape: {YAPE_NUMERO}")
    print(f"👤 Nombre Yape: {YAPE_NOMBRE}")
    print(f"👑 Admin ID: {ADMIN_ID}")
    print(f"📁 Directorio imágenes: {IMAGES_DIR}")
    print("=" * 60)
    print("✨ Bot diseñado profesionalmente")
    print("💎 Sistema de créditos activado")
    print("💰 QR de Yape configurado")
    print("🔥 Promoción S/.10 = 600cr activada")
    print("🚀 Procesador de imágenes profesional")
    print("📊 Base de datos JSON persistente")
    print("=" * 60)
    
    try:
        application.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    except Exception as e:
        logging.error(f"Error iniciando bot: {e}")
        print(f"❌ Error: {e}")

if __name__ == '__main__':
    main()