"""
ia_engine.py — Motor de IA Local do Sistema ANTE
Classificador de Intencoes usando TF-IDF + Regressao Logistica (Scikit-Learn)

Treina em < 1 segundo na inicializacao e classifica intencoes de mensagens
de usuarios do Telegram sem depender de APIs externas (Azure, OpenAI, etc.).
"""
import json
import os

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

# Caminho do ficheiro de treino (relativo ao diretorio do script)
CAMINHO_DADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_treino.json")


class IA_Classificador:
    """
    Classificador de intencoes baseado em TF-IDF + LogisticRegression.
    Treina localmente com dados em dados_treino.json.
    """

    def __init__(self):
        self.vectorizer = TfidfVectorizer()
        self.model = LogisticRegression(max_iter=1000)
        self.treinado = False

    def treinar_modelo(self, caminho_json=CAMINHO_DADOS):
        """Le o JSON de treino, treina o modelo e deixa pronto em memoria."""
        if not os.path.exists(caminho_json):
            print(f"[IA ANTE] ERRO: Arquivo {caminho_json} nao encontrado!")
            return False

        with open(caminho_json, "r", encoding="utf-8") as f:
            dados = json.load(f)

        X_texto = []
        y_intencao = []

        # Mapeia o JSON de treino para vetores da IA
        for intencao, frases in dados.items():
            for frase in frases:
                X_texto.append(frase.lower())
                y_intencao.append(intencao)

        # Processo de Extracao de Features e Treino Matematico da IA
        X_vetorizado = self.vectorizer.fit_transform(X_texto)
        self.model.fit(X_vetorizado, y_intencao)
        self.treinado = True

        total_frases = len(X_texto)
        total_intencoes = len(dados.keys())
        print(f"[IA ANTE] Rede Linear treinada! {total_frases} frases | {total_intencoes} intencoes: {list(dados.keys())}")
        return True

    def predizer(self, texto_usuario):
        """
        Classifica a intencao do texto recebido.

        Retorna:
            Nome da intencao detectada ou 'None' se abaixo do limiar de confianca.
        """
        if not self.treinado:
            print("[IA ANTE] AVISO: Modelo nao treinado. Retornando None.")
            return "None"

        # Converte a frase do usuario no mesmo formato matematico do treino
        vetor_usuario = self.vectorizer.transform([texto_usuario.lower()])

        # Predicao da IA com calculo de probabilidade
        probabilidades = self.model.predict_proba(vetor_usuario)
        max_prob = probabilidades.max()

        # Limiar dinamico: frases curtas (1-2 palavras) aceitam menos confianca
        palavras = len(texto_usuario.split())
        threshold = 0.30 if palavras <= 2 else 0.45

        # Limiar de confianca (Threshold)
        if max_prob < threshold:
            print(f"[IA ANTE] Baixa confianca ({max_prob:.1%}) para: '{texto_usuario}' -> None")
            return "None"

        intencao = self.model.predict(vetor_usuario)[0]
        print(f"[IA ANTE] '{texto_usuario}' -> {intencao} ({max_prob:.1%})")
        return intencao

    def extrair_entidades(self, texto_usuario):
        """
        Extrai entidades simples (Aluno, Motorista, Escola/Local) do texto usando NLP baseado em regras.
        Retorna uma lista de dicionários com as entidades encontradas.
        """
        import re
        entidades = []
        
        # 1. Padrões comuns para Aluno (captura nomes próprios após gatilhos)
        padrao_aluno = re.compile(
            r'(?:filho|filha|aluno|aluna|crianca|estudante|registrar o|registrar a|cadastrar o|cadastrar a)\s+([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)*)'
        )
        # Tenta com letras capitalizadas primeiro
        match_aluno = padrao_aluno.search(texto_usuario)
        if not match_aluno:
            # Fallback sem case sensitive mas apenas para a primeira palavra do nome
            padrao_aluno_nocase = re.compile(
                r'(?:filho|filha|aluno|aluna|crianca|estudante|registrar o|registrar a|cadastrar o|cadastrar a)\s+([a-zà-ú]+)', re.IGNORECASE
            )
            match_aluno = padrao_aluno_nocase.search(texto_usuario)
            
        if match_aluno:
            entidades.append({
                "categoria": "ALUNO",
                "valor": match_aluno.group(1).strip().title()
            })
            
        # 2. Padrões comuns para Motorista
        padrao_motorista = re.compile(
            r'(?:motorista|tio|tia|van do|van da)\s+([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)*)'
        )
        match_motorista = padrao_motorista.search(texto_usuario)
        if not match_motorista:
            padrao_motorista_nocase = re.compile(
                r'(?:motorista|tio|tia|van do|van da)\s+([a-zà-ú]+)', re.IGNORECASE
            )
            match_motorista = padrao_motorista_nocase.search(texto_usuario)
            
        if match_motorista:
            nome_motorista = match_motorista.group(1).strip().title()
            if not any(e["valor"] == nome_motorista for e in entidades):
                entidades.append({
                    "categoria": "MOTORISTA",
                    "valor": nome_motorista
                })
                
        # 3. Padrões para Escolas/Destinos
        padrao_escola = re.compile(
            r'(?:colegio|colégio|escola|emef)\s+([a-zà-ú]+(?:\s+[a-zà-ú]+)*)', re.IGNORECASE
        )
        match_escola = padrao_escola.search(texto_usuario)
        if match_escola:
            entidades.append({
                "categoria": "DESTINO",
                "valor": match_escola.group(0).strip().title()
            })
            
        return entidades


# Instancia global para o sistema — treinada uma vez ao importar
ia_ante = IA_Classificador()

