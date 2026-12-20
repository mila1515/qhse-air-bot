import os
import time

from langchain_openai import ChatOpenAI
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chains.retrieval import create_retrieval_chain
from langchain_core.documents import Document
from src.db.session import SessionLocal
from src.db.models import MesureWAQI
from src.config import get_settings
from src.rag.loader.db_exporter import export_db_to_txt, format_waqi
from src.rag.loader.document_loader import DocumentLoader
from src.rag.splitter.text_splitter import DocumentSplitter
from src.rag.vectorstore.vector_store import VectorStoreManager
from src.rag.retriever.retriever import get_retriever
from src.rag.prompts.qhse_prompts import get_qhse_prompt
from src.rag.prompts.reformulation_prompt import get_reformulation_prompt
from src.rag.prompts.summary_prompt import get_summary_prompt
from src.monitoring.logger import logger
from src.monitoring.metrics import RAG_QUERY_LATENCY, RAG_FALLBACK_COUNT, RAG_RETRIEVAL_SCORE

class RAGPipeline:
    SUMMARY_KEYWORDS = (
        "résume", "resume", "synthèse", "synthese", "resumer", "résumer",
        "synthetiser", "synthétiser", "summary", "summarize",
    )
    AIR_QUALITY_KEYWORDS = ("qualité de l'air", "pollution", "waqi", "aqi", "air quality", "indice", "air")

    def __init__(self):
        self.chain = None
        self.llm = None
        self.llm_primary = None
        self.llm_fallback = None
        self.retriever = None
        self.combine_docs_chain = None
        self.fallback_docs_chain = None
        self.summary_chain = None

    def ingest_data(self):
        """
        Exécute le pipeline d'ingestion complet :
        1. Export des données SQL -> Texte
        2. Chargement des fichiers (PDF, TXT)
        3. Découpage (Splitting)
        4. Indexation (VectorStore)
        """
        logger.info("🚀 Démarrage de l'ingestion des données RAG...")
        
        # 1. Export SQL
        export_db_to_txt()

        # 2. Chargement
        data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
        loader = DocumentLoader(data_dir)
        docs = loader.load_documents()
        
        if not docs:
            logger.warning("⚠️ Aucun document trouvé. L'indexation est annulée.")
            return

        # 3. Découpage
        splitter = DocumentSplitter()
        chunks = splitter.split_documents(docs)

        # 4. Indexation
        manager = VectorStoreManager()
        manager.create_vectorstore(chunks)
        logger.info("✅ Ingestion terminée avec succès.")

    def initialize_chain(self):
        """Initialise la chaîne RAG (LLM + Retriever)."""
        settings = get_settings()
        openai_api_key = settings.OPENAI_API_KEY
        deepseek_api_key = settings.DEEPSEEK_API_KEY

        self.llm_primary = None
        self.llm_fallback = None
        
        # 1. Configuration OpenAI (Priorité 1)
        if openai_api_key:
            try:
                logger.info("🔷 Initialisation LLM Principal : OpenAI Standard")
                self.llm_primary = ChatOpenAI(
                    model=settings.OPENAI_MODEL_NAME,
                    api_key=openai_api_key,
                    temperature=0
                )
                logger.info("✅ LLM Principal (OpenAI Standard) initialisé.")
            except Exception as e:
                logger.warning(f"⚠️ Erreur init OpenAI Standard : {e}")
        
        # 2. Configuration DeepSeek (Priorité 2 ou Fallback)
        if deepseek_api_key:
            try:
                llm_deepseek = ChatOpenAI(
                    model=settings.DEEPSEEK_MODEL_NAME,
                    api_key=deepseek_api_key,
                    base_url=settings.DEEPSEEK_BASE_URL,
                    temperature=0
                )
                
                if self.llm_primary is None:
                    logger.info("🔷 Initialisation LLM Principal : DeepSeek")
                    self.llm_primary = llm_deepseek
                else:
                    logger.info("🛡️ Initialisation LLM Fallback : DeepSeek")
                    self.llm_fallback = llm_deepseek
                    
                logger.info("✅ LLM DeepSeek initialisé.")
            except Exception as e:
                logger.warning(f"⚠️ Erreur init DeepSeek : {e}")
        
        if not self.llm_primary:
            logger.error("❌ Aucune configuration LLM valide (OpenAI ou DeepSeek) trouvée.")
            raise ValueError("Configuration LLM manquante.")
            
        # Compatibilité ascendante
        self.llm = self.llm_primary

        logger.info("🔗 Initialisation du pipeline RAG...")
        
        # Retriever
        # Optimisation : k=3 pour réduire le contexte et accélérer la génération
        self.retriever = get_retriever(k=3)
        
        # Prompt
        prompt = get_qhse_prompt()
        summary_prompt = get_summary_prompt()
        
        # Chains
        self.combine_docs_chain = create_stuff_documents_chain(self.llm, prompt)
        
        if self.llm_fallback:
            self.fallback_docs_chain = create_stuff_documents_chain(self.llm_fallback, prompt)
            logger.info("✅ Chaîne de fallback initialisée.")
        
        self.summary_chain = create_stuff_documents_chain(self.llm, summary_prompt)
        
        # On garde quand même self.chain pour rétrocompatibilité
        self.chain = create_retrieval_chain(self.retriever, self.combine_docs_chain)
        logger.info("✅ Pipeline RAG prêt.")

    def _get_realtime_waqi_doc(self, question: str):
        """Récupère les données WAQI temps réel si la question concerne la qualité de l'air."""
        question_lower = question.lower()
        if not any(k in question_lower for k in self.AIR_QUALITY_KEYWORDS):
            return None
            
        db = SessionLocal()
        try:
            # Chercher si une ville connue est mentionnée
            cities = db.query(MesureWAQI.ville).distinct().all()
            found_city = None
            
            # Priorité aux villes exactes
            for (city_name,) in cities:
                if city_name.lower() in question_lower:
                    found_city = city_name
                    break
            
            if found_city:
                measure = db.query(MesureWAQI).filter(MesureWAQI.ville == found_city).order_by(MesureWAQI.date_collecte.desc()).first()
                if measure:
                    # On force l'injection en haut de liste
                    content = f"--- 🚨 DONNÉES TEMPS RÉEL (Date: {measure.date_collecte}) ---\n" + format_waqi(measure)
                    logger.info(f"⚡ Injection donnée temps réel pour {found_city}")
                    return Document(page_content=content, metadata={"source": "realtime_db"})
                    
        except Exception as e:
            logger.error(f"Erreur lors de la récupération WAQI temps réel : {e}")
        finally:
            db.close()
            
        return None

    def reformulate_question(self, question: str) -> str:
        """Reformule la question utilisateur pour optimiser la recherche vectorielle."""
        if not self.llm:
            self.initialize_chain()
            
        try:
            reformulation_prompt = get_reformulation_prompt()
            formatted_prompt = reformulation_prompt.format(input=question)
            response = self.llm.invoke(formatted_prompt)
            reformulated = response.content.strip()
            logger.info(f"🔄 Reformulation : '{question}' -> '{reformulated}'")
            return reformulated
        except Exception as e:
            logger.warning(f"⚠️ Échec de la reformulation : {e}. Utilisation de la question originale.")
            return question

    def query(self, question: str) -> str:
        """Pose une question au RAG avec étape de reformulation obligatoire et détection d'intention (Résumé vs Question)."""
        start_time = time.time()
        
        if not self.chain:
            self.initialize_chain()
        
        try:
            logger.info(f"❓ Question originale : {question}")
            
            # Détection d'intention simple (avant reformulation pour ne pas perdre l'intention)
            is_summary = any(keyword in question.lower() for keyword in self.SUMMARY_KEYWORDS)

            # 1. Reformulation désactivée pour la performance : la question est utilisée telle quelle.
            #    (Pour la réactiver : reformulated_question = self.reformulate_question(question))
            reformulated_question = question

            # 2. Récupération des documents (Retrieval)
            logger.info(f"🔍 Recherche vectorielle avec : '{reformulated_question}'")
            
            # Utilisation directe du vectorstore pour récupérer les scores de similarité
            try:
                # On suppose que le retriever est un VectorStoreRetriever
                k_val = self.retriever.search_kwargs.get("k", 3)
                docs_and_scores = self.retriever.vectorstore.similarity_search_with_score(reformulated_question, k=k_val)
                
                # Séparation des docs et des scores
                docs = [doc for doc, _ in docs_and_scores]
                scores = [score for _, score in docs_and_scores]
                
                # Calcul de la moyenne des scores (L2 Distance : Plus bas = Meilleur)
                if scores:
                    avg_score = sum(scores) / len(scores)
                    RAG_RETRIEVAL_SCORE.set(avg_score)
                    logger.info(f"📊 Score moyen de retrieval (L2 Distance): {avg_score:.4f}")
                else:
                    RAG_RETRIEVAL_SCORE.set(0) # Pas de docs
                    
            except AttributeError:
                # Fallback si le retriever n'est pas standard ou mocké
                logger.warning("⚠️ Impossible de récupérer les scores (retriever non standard). Utilisation de invoke().")
                docs = self.retriever.invoke(reformulated_question)
            
            # Injection prioritaire des données temps réel (WAQI)
            realtime_doc = self._get_realtime_waqi_doc(question)
            if realtime_doc:
                logger.info("⚡ Donnée temps réel injectée en priorité")
                docs.insert(0, realtime_doc)
            
            # 3. Sélection du prompt et génération
            if is_summary:
                logger.info("📝 Mode détecté : RÉSUMÉ (Summary Prompt)")
                # Le prompt de résumé ne prend que {context}
                response = self.summary_chain.invoke({
                    "context": docs
                })
            else:
                logger.info("📝 Mode détecté : QUESTION/RÉPONSE STANDARD (QHSE Prompt)")
                # Le prompt QHSE prend {input} et {context}
                
                try:
                    # Chaîne Principale (OpenAI)
                    response = self.combine_docs_chain.invoke({
                        "input": question,  # Question  pour la réponse
                        "context": docs
                    })
                except Exception as e_main:
                    logger.error(f"❌ Erreur du LLM Principal : {e_main}")
                    
                    if self.fallback_docs_chain:
                        logger.warning("🛡️ Bascule vers le LLM de secours (Fallback)...")
                        RAG_FALLBACK_COUNT.inc()
                        try:
                            response = self.fallback_docs_chain.invoke({
                                "input": question,
                                "context": docs
                            })
                            logger.info("✅ Réponse générée par le LLM de secours.")
                        except Exception as e_fallback:
                            logger.error(f"❌ Erreur du LLM de secours : {e_fallback}")
                            raise  # Si le fallback échoue aussi, on remonte l'erreur
                    else:
                        raise
            
            # Gestion du format de réponse
            answer = response
            if isinstance(response, dict) and "answer" in response:
                answer = response["answer"]
            elif hasattr(response, "content"):
                answer = response.content
                
            return answer

        except Exception as e:
            logger.error(f"❌ Erreur RAG : {e}")
            return "⚠️ Le système est actuellement en maintenance ou rencontre une surcharge temporaire. Veuillez réessayer plus tard."
        
        finally:
            # Enregistrement de la latence
            latency = time.time() - start_time
            RAG_QUERY_LATENCY.set(latency)
            logger.info(f"⏱️ Temps de réponse RAG : {latency:.2f}s")

# Instance globale pour usage facile
rag_pipeline = RAGPipeline()
