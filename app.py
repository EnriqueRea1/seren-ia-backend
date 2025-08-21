from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import os
from datetime import datetime
import logging

app = Flask(__name__)
CORS(app)  # Habilitar CORS para requests desde Flutter

# Configurar logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuración
OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY')
OPENROUTER_URL = 'https://openrouter.ai/api/v1/chat/completions'

# Verificar que la API key esté configurada
if not OPENROUTER_API_KEY:
    logger.error("❌ OPENROUTER_API_KEY no está configurada en las variables de entorno")
    raise ValueError("OPENROUTER_API_KEY es requerida")

def obtener_prompt_personalizado(total, level, carrera, cuestionario):
    """Genera el prompt personalizado para OpenRouter"""
    
    descripciones_niveles = ['mínimo', 'leve', 'moderado', 'severo']
    nivel_texto = descripciones_niveles[level]
    
    tipo_evaluacion = {
        'BAI': 'Ansiedad (Beck Anxiety Inventory)',
        'BDI': 'Depresión (Beck Depression Inventory)', 
        'PSS': 'Estrés Percibido (Perceived Stress Scale)'
    }.get(cuestionario, 'Evaluación psicológica')
    
    contextos_nivel = {
        0: 'Este es un nivel muy positivo. Enfócate en técnicas de mantenimiento del bienestar.',
        1: 'Este es un nivel leve que requiere atención preventiva y técnicas de autocuidado.',
        2: 'Este es un nivel moderado que requiere estrategias activas de manejo y posible apoyo adicional.',
        3: 'Este es un nivel severo que requiere atención inmediata y apoyo profesional.'
    }
    
    contexto_nivel = contextos_nivel.get(level, '')
    
    return f"""
Eres un psicólogo especializado en salud mental estudiantil. Un estudiante de {carrera} ha completado la evaluación de {tipo_evaluacion} con estos resultados:

- Puntaje: {total}
- Nivel: {nivel_texto} ({level}/3)
- Contexto: {contexto_nivel}

Proporciona una recomendación específica (que sea bastante breve) con este formato EXACTO:

📌 Interpretación del resultado
[Texto breve de 1-2 oraciones explicando el nivel]

💡 Estrategias recomendadas
1. [Primera estrategia práctica]
2. [Segunda estrategia práctica]
3. [Tercera estrategia opcional]

✨ Palabras finales
[Mensaje motivacional breve]

REGLAS ESTRICTAS:
- NO uses markdown (**negritas** o _cursivas_)
- NO uses asteriscos para énfasis
- Usa solo los emojis proporcionados (📌💡✨) como separadores
- Mantén un tono empático pero profesional
- Enfócate en acciones que el estudiante pueda realizar por sí mismo
"""

@app.route('/', methods=['GET'])
def health_check():
    """Endpoint de verificación de salud"""
    return jsonify({
        'status': 'ok',
        'service': 'SerenIA Recommendations API',
        'timestamp': datetime.utcnow().isoformat(),
        'version': '1.0.0'
    })

@app.route('/api/recomendacion', methods=['POST'])
def obtener_recomendacion():
    """Endpoint para obtener recomendaciones psicológicas"""
    
    try:
        # Validar que sea una request POST con JSON
        if not request.is_json:
            return jsonify({'error': 'Content-Type debe ser application/json'}), 400
        
        data = request.get_json()
        
        # Validar campos requeridos
        campos_requeridos = ['total', 'level', 'carrera', 'cuestionario']
        for campo in campos_requeridos:
            if campo not in data:
                return jsonify({'error': f'Campo requerido faltante: {campo}'}), 400
        
        # Extraer y validar datos
        total = data['total']
        level = data['level']
        carrera = data['carrera']
        cuestionario = data['cuestionario']
        
        # Validaciones básicas
        if not isinstance(total, int) or total < 0:
            return jsonify({'error': 'total debe ser un entero positivo'}), 400
            
        if not isinstance(level, int) or level not in [0, 1, 2, 3]:
            return jsonify({'error': 'level debe ser 0, 1, 2 o 3'}), 400
            
        if cuestionario not in ['BAI', 'BDI', 'PSS']:
            return jsonify({'error': 'cuestionario debe ser BAI, BDI o PSS'}), 400
        
        # Generar prompt
        prompt = obtener_prompt_personalizado(total, level, carrera, cuestionario)
        
        logger.info(f"Procesando recomendación para {cuestionario}, nivel {level}")
        
        # Llamar a OpenRouter
        headers = {
            'Authorization': f'Bearer {OPENROUTER_API_KEY}',
            'Content-Type': 'application/json',
            'HTTP-Referer': 'https://serenia-app.onrender.com',  # Cambia por tu dominio
            'X-Title': 'SerenIA'
        }
        
        payload = {
            'model': 'anthropic/claude-3-haiku:beta',
            'messages': [
                {
                    'role': 'system',
                    'content': 'Eres un psicólogo especializado en salud mental estudiantil. Proporciona recomendaciones empáticas y profesionales basadas en resultados de cuestionarios psicológicos.'
                },
                {
                    'role': 'user', 
                    'content': prompt
                }
            ],
            'max_tokens': 300,
            'temperature': 0.7
        }
        
        response = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=30)
        
        logger.info(f"OpenRouter response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            
            if 'choices' in result and len(result['choices']) > 0:
                recomendacion = result['choices'][0]['message']['content'].strip()
                
                return jsonify({
                    'success': True,
                    'recomendacion': recomendacion,
                    'metadata': {
                        'cuestionario': cuestionario,
                        'nivel': level,
                        'puntaje': total,
                        'timestamp': datetime.utcnow().isoformat()
                    }
                })
            else:
                logger.error("Respuesta vacía de OpenRouter")
                return jsonify({'error': 'Respuesta vacía del servicio de IA'}), 500
                
        else:
            # Manejar errores específicos de OpenRouter
            error_detail = ""
            try:
                error_data = response.json()
                if 'error' in error_data:
                    error_detail = error_data['error'].get('message', str(error_data['error']))
            except:
                error_detail = response.text
            
            logger.error(f"Error OpenRouter {response.status_code}: {error_detail}")
            
            error_messages = {
                401: 'Error de autenticación con el servicio de IA',
                402: 'Límite de créditos excedido en el servicio de IA',
                429: 'Demasiadas solicitudes, intenta más tarde',
                500: 'Error interno del servicio de IA'
            }
            
            message = error_messages.get(response.status_code, f'Error del servicio de IA: {response.status_code}')
            
            return jsonify({
                'error': message,
                'details': error_detail if error_detail else None
            }), 500
            
    except requests.exceptions.Timeout:
        logger.error("Timeout en llamada a OpenRouter")
        return jsonify({'error': 'Timeout en el servicio de IA'}), 504
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error de conexión con OpenRouter: {str(e)}")
        return jsonify({'error': 'Error de conexión con el servicio de IA'}), 502
        
    except Exception as e:
        logger.error(f"Error inesperado: {str(e)}")
        return jsonify({'error': 'Error interno del servidor'}), 500

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint no encontrado'}), 404

@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({'error': 'Método HTTP no permitido'}), 405

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Error interno del servidor'}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'
    
    logger.info(f"🚀 Iniciando SerenIA API en puerto {port}")
    logger.info(f"🔑 API Key configurada: {'✅' if OPENROUTER_API_KEY else '❌'}")
    
    app.run(host='0.0.0.0', port=port, debug=debug)