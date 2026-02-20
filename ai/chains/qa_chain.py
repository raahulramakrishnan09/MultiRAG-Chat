import re
from typing import Any, Dict, List

# REFACTOR: Import new Runnable interfaces for LangChain 1.0 compatibility
from langchain_core.runnables import RunnablePassthrough, RunnableSequence
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.documents import Document

# REFACTOR: Removed deprecated imports:
# - from langchain.chains.question_answering import load_qa_chain
# - from langchain.chains import LLMChain
# - from langchain.memory import ConversationBufferMemory

class EnhancedQAChain:
    """
    REFACTOR: Complete rewrite using LangChain 1.0 Runnable patterns
    
    Changes from original:
    1. LLMChain -> RunnableSequence (prompt | llm | parser)
    2. load_qa_chain -> Custom runnable QA implementation
    3. .run() -> .invoke() method calls
    4. Memory handling updated for new patterns
    """
    
    def __init__(self, llm, retriever):
        self.llm = llm
        self.retriever = retriever
        
        # REFACTOR: Initialize runnable chains instead of LangChain memory
        # Memory is now handled at the application level rather than chain level
        self._setup_runnable_chains()
        self._setup_conversation_patterns()
    
    def _setup_conversation_patterns(self):
        """Define patterns for basic conversation handling - unchanged logic"""
        self.greeting_patterns = [
            r'\b(hi|hello|hey|good morning|good afternoon|good evening)\b',
            r'\bhow are you\b',
            r'\bwhat\'s up\b',
            r'\bhowdy\b',
            r'\bgreetings\b'
        ]
        
        self.help_patterns = [
            r'\b(help|assist|support)\b',
            r'\bwhat can you do\b',
            r'\bwhat are you\b',
            r'\bwho are you\b',
            r'\bcan you help\b'
        ]
        
        self.thanks_patterns = [
            r'\b(thank you|thanks|thx|appreciate)\b',
            r'\bthank you very much\b'
        ]
        
        self.goodbye_patterns = [
            r'\b(bye|goodbye|see you|farewell|talk to you later|ttyl)\b',
            r'\bgood night\b',
            r'\bcatch you later\b'
        ]
    
    def _is_conversational_query(self, question):
        """Check if the question is a basic conversational query - unchanged logic"""
        question_lower = question.lower().strip()
        
        # Check for greetings
        for pattern in self.greeting_patterns:
            if re.search(pattern, question_lower, re.IGNORECASE):
                return "greeting"
        
        # Check for help requests
        for pattern in self.help_patterns:
            if re.search(pattern, question_lower, re.IGNORECASE):
                return "help"
        
        # Check for thanks
        for pattern in self.thanks_patterns:
            if re.search(pattern, question_lower, re.IGNORECASE):
                return "thanks"
        
        # Check for goodbyes
        for pattern in self.goodbye_patterns:
            if re.search(pattern, question_lower, re.IGNORECASE):
                return "goodbye"
        
        return None
    
    def _generate_conversational_response(self, query_type, question):
        """Generate appropriate responses for conversational queries - unchanged logic"""
        responses = {
            "greeting": [
                "Hello! I'm here to help you. What would you like to know?",
                "Hi there! I'm ready to support you with your queries. How may I assist you today?",
                "Hello! I'm your document assistant. Feel free to ask me anything about the uploaded files.",
                "Hey! I'm ready to help you explore. What are you looking for?"
            ],
            "help": [
                f"As an AI assistant, I can help you find information from uploaded documents.",
                "I can help you find information from the documents that have been uploaded to the system. Simply ask me questions about any topic, and I'll search through the available files to give you accurate answers based on the content.",
                "I'm designed to help you navigate and understand the information in our document collection. You can ask me about specific topics, request summaries, or inquire about details from the uploaded files. What would you like to explore?"
            ],
            "thanks": [
                "You're welcome! I'm happy to help. Is there anything else you'd like to know about the documents?",
                "My pleasure! Feel free to ask if you have more questions about the uploaded content.",
                "Glad I could help! Let me know if you need assistance with anything else from the documents."
            ],

            "thank you": [
                "You're welcome! I'm happy to help. Is there anything else you'd like to know about the documents?",
                "My pleasure! Feel free to ask if you have more questions about the uploaded content.",
                "Glad I could help! Let me know if you need assistance with anything else from the documents."
            ],

            "goodbye": [
                "Goodbye! Feel free to come back anytime if you have questions about the documents.",
                "See you later! I'll be here whenever you need help with the document information.",
                "Take care! Don't hesitate to return if you need to find more information from the documents."
            ]
        }
        
        import random
        return random.choice(responses.get(query_type, responses["help"]))
    
    def _setup_runnable_chains(self):
        """
        REFACTOR: Setup runnable chains using new LangChain 1.0 patterns
        
        Replaces:
        - LLMChain -> RunnableSequence (prompt | llm | parser)
        - load_qa_chain -> Custom runnable QA chain
        """
        
        # REFACTOR: Create rephrase chain using Runnable pattern
        # Old: LLMChain(llm=self.llm, prompt=self.rephrase_prompt)
        # New: RunnableSequence with prompt | llm | parser
        rephrase_template = """Given the following question, rephrase it as a clear, concise statement of what the user is asking about. Keep it under 15 words and make it sound natural.

Original question: {question}
Rephrased: """
        
        self.rephrase_prompt = PromptTemplate(
            input_variables=["question"],
            template=rephrase_template
        )
        
        # REFACTOR: Create runnable sequence for rephrasing
        self.rephrase_chain = (
            self.rephrase_prompt 
            | self.llm 
            | StrOutputParser()
        )
        
        # REFACTOR: Create QA chain using custom runnable implementation
        # This replaces the deprecated load_qa_chain functionality
        qa_template = """You are a helpful AI assistant that answers questions based ONLY on the provided document context.

Context: {context}

Question: {question}

Instructions:
- If you can answer the question using the provided context, give a comprehensive and accurate answer.
- If the context contains relevant information but doesn't fully answer the question, provide what information you can and note what's missing.
- If the question cannot be answered using the provided context, respond with EXACTLY:
  "I couldn't find relevant information for '{rephrased_question}' in the uploaded documents. Feel free to rephrase your question or try asking about a different topic that might be covered in the documents."
- Do not make up information not in the context.
- Do not apologize excessively or provide long explanations about your limitations.

Answer:"""
        
        self.qa_prompt = PromptTemplate(
            input_variables=["context", "question", "rephrased_question"],
            template=qa_template
        )
        
        # REFACTOR: Create custom runnable QA chain
        # This replaces load_qa_chain with a custom implementation
        def format_docs(docs: List[Document]) -> str:
            """Format documents for context - helper function for runnable chain"""
            if not docs:
                return ""
            return "\n\n".join([doc.page_content for doc in docs])
        
        # REFACTOR: Create the QA runnable sequence
        # This is the new pattern for document-based QA in LangChain 1.0
        self.qa_chain = (
            {
                "context": lambda x: format_docs(x["docs"]),
                "question": lambda x: x["question"],
                "rephrased_question": lambda x: x.get("rephrased_question", x["question"])
            }
            | self.qa_prompt
            | self.llm
            | StrOutputParser()
        )
    
    def __call__(self, inputs):
        """
        REFACTOR: Main processing method updated for Runnable patterns
        
        Changes:
        1. Use .invoke() instead of .run()
        2. Use retriever.invoke() instead of get_relevant_documents()
        3. Handle new chain interfaces
        """
        question = inputs["question"]
        chat_history = inputs.get("chat_history", [])
        
        # First check if this is a conversational query - unchanged logic
        query_type = self._is_conversational_query(question)
        
        if query_type:
            # Handle conversational queries without document search - unchanged logic
            answer = self._generate_conversational_response(query_type, question)
            return {
                "answer": answer,
                "source_documents": [],
                "query_type": query_type
            }
        
        # REFACTOR: Use retriever.invoke() instead of get_relevant_documents()
        # This is the new LangChain 1.0 interface for retrievers
        try:
            docs = self.retriever.invoke(question)
        except Exception as e:
            # Fallback to empty docs if retrieval fails
            docs = []
        
        # REFACTOR: Use rephrase_chain.invoke() instead of .run()
        try:
            rephrased = self.rephrase_chain.invoke({"question": question})
            rephrased = rephrased.strip().replace('"', '').replace("'", "").strip()
            if not rephrased:
                rephrased = question
        except Exception as e:
            # Fallback to original question if rephrasing fails
            rephrased = question
        
        # Check if we found any relevant documents
        if not docs or all(not doc.page_content.strip() for doc in docs):
            # No relevant documents found
            return {
                "answer": f'I couldn\'t find relevant information for "{rephrased}" in the uploaded documents. Feel free to rephrase your question or try asking about a different topic that might be covered in the documents.',
                "source_documents": [],
                "rephrased_question": rephrased
            }
        
        # REFACTOR: Use qa_chain.invoke() with new input format
        try:
            result = self.qa_chain.invoke({
                "docs": docs,
                "question": question,
                "rephrased_question": rephrased
            })
        except Exception as e:
            # Fallback response if QA chain fails
            result = f'I couldn\'t find relevant information for "{rephrased}" in the uploaded documents. Feel free to rephrase your question or try asking about a different topic that might be covered in the documents.'
        
        return {
            "answer": result,
            "source_documents": docs,
            "rephrased_question": rephrased
        }

def create_qa_chain(llm, retriever):
    """
    Factory function to create QA chain - interface unchanged for backward compatibility
    
    REFACTOR NOTE: This function maintains the same interface as the original,
    but now returns a chain that uses the new Runnable patterns internally.
    """
    return EnhancedQAChain(llm, retriever)