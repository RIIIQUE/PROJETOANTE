from flask import Blueprint, request, jsonify
from ia_engine import ia_ante

nlp_bp = Blueprint('nlp', __name__)

@nlp_bp.route('/api/nlp/classificar', methods=['POST'])
def classificar_nlp():
    """Classifica a intencao de uma mensagem usando o motor de IA local (Scikit-Learn TF-IDF)
    e extrai entidades.
    Rota principal consumida pelo n8n em substituicao ao Azure CLU.
    """
    dados = request.get_json() or {}
    texto = dados.get('texto', '').strip()

    if not texto:
        return jsonify({"error": "Parametro 'texto' obrigatorio"}), 400

    import json
    import os
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "central_config.json")
    ia_ativa = True
    if os.path.exists(config_path):
        try:
            with open(config_path, "r") as f_cfg:
                config_data = json.load(f_cfg)
                ia_ativa = config_data.get("ia_classificador_ativa", True)
        except Exception:
            pass

    if ia_ativa:
        intencao_detectada = ia_ante.predizer(texto)
        entidades_detectadas = ia_ante.extrair_entidades(texto)
    else:
        print(f"[NLP MOCK] NLP desativado no painel. Ignorando classificação para: '{texto}'")
        intencao_detectada = "None"
        entidades_detectadas = []
    
    return jsonify({
        "status": "success",
        "intencao": intencao_detectada,
        "entidades": entidades_detectadas,
        "texto": texto
    }), 200

# Alias de compatibilidade com o endpoint anterior
@nlp_bp.route('/api/classificar-intencao', methods=['POST'])
def classificar_intencao():
    """Alias para /api/nlp/classificar (compatibilidade retroativa)."""
    return classificar_nlp()
