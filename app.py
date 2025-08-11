import os
import re
import sqlite3
from datetime import datetime
from typing import Dict, Any, Optional
import os
import re
import sqlite3
from datetime import datetime
from typing import Dict, Any, Optional
import spacy
import nltk
from nltk.corpus import stopwords
import google.generativeai as genai
from flask import Flask, request, jsonify, send_from_directory, abort
from flask_cors import CORS
from dotenv import load_dotenv
import sys
import io
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.mixture import GaussianMixture
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from statsmodels.tsa.arima.model import ARIMA
import torch
import torch.nn as nn
import torch.optim as optim
import joblib
import warnings
from pmdarima import auto_arima
import statsmodels.api as sm
from prophet import Prophet

# Suppress warnings
warnings.filterwarnings('ignore')

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='ignore')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='ignore')

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__, static_folder=os.path.dirname(os.path.abspath(__file__)))
CORS(app)

# Constants
DB_PATH = 'finance.db'
DEFAULT_CATEGORY = "Miscellaneous"
CATEGORIES = {
    "Food": {
        "keywords": ["groceries", "restaurant", "dining", "food", "eat", "lunch", "dinner", "breakfast"],
        "weight": 0.8
    },
    "Transport": {
        "keywords": ["uber", "taxi", "gas", "parking", "transit", "bus", "train", "subway", "fuel"],
        "weight": 0.7
    },
    "Housing": {
        "keywords": ["rent", "mortgage", "utilities", "electric", "water", "internet", "cable"],
        "weight": 0.9
    },
    "Entertainment": {
        "keywords": ["movie", "concert", "netflix", "spotify", "game", "hobby"],
        "weight": 0.4
    },
    "Shopping": {
        "keywords": ["clothes", "electronics", "amazon", "purchase", "buy"],
        "weight": 0.5
    }
}

class FinanceChatbot:
    def __init__(self, db_path: str = DB_PATH):
        """Initialize the chatbot with NLP models and database connection"""
        try:
            # Initialize NLP tools
            self.nlp = spacy.load("en_core_web_sm")
            nltk.download('punkt')
            nltk.download('stopwords')
            self.stop_words = set(stopwords.words('english'))
            
            # Configure Gemini
            api_key = 'AIzaSyCyq7UX2QgV4m5t4wWAIlidqInJOYcGKQQ'
            if not api_key:
                raise ValueError("GEMINI_API_KEY not found in environment variables")
            genai.configure(api_key=api_key)
            self.gemini = genai.GenerativeModel('gemini-pro')
            
            # Database connection
            self.db_path = db_path
            self._init_db()
            
            # Initialize ML models
            self.user_segment_model = None
            self.spending_forecast_model = None
            self.anomaly_detection_model = None
            self._init_models()
            
            print("✅ Chatbot initialized successfully")
        except Exception as e:
            print(f"Initialization error: {e}")
            raise
    
    def _init_models(self):
        """Initialize machine learning models"""
        # Initialize with simple models by default
        self.user_segment_model = KMeans(n_clusters=4, random_state=42)
        self.spending_forecast_model = ARIMA([0], order=(1,1,1))
        self.anomaly_detection_model = IsolationForest(contamination=0.05, random_state=42)
        
        # Advanced models will be loaded when needed
        self.advanced_models_initialized = False
        
    def _init_advanced_models(self):
        """Initialize advanced models when needed"""
        if not self.advanced_models_initialized:
            try:
                # User segmentation
                self.gmm_model = GaussianMixture(n_components=4, random_state=42)
                self.pca = PCA(n_components=2)
                
                # Spending forecast
                self.prophet_model = Prophet()
                self.lstm_model = self._build_lstm_model()
                
                # Anomaly detection
                self.autoencoder = self._build_autoencoder()
                
                self.advanced_models_initialized = True
                print("✅ Advanced models initialized")
            except Exception as e:
                print(f"Advanced model initialization error: {e}")
    
    
    def _build_lstm_model(self):
    
        class LSTMModel(nn.Module):
            def __init__(self, input_size=1, hidden_layer_size=50, output_size=1, num_layers=2):
                super().__init__()
                self.hidden_layer_size = hidden_layer_size
                self.lstm = nn.LSTM(input_size, hidden_layer_size, num_layers, batch_first=True)
                self.dropout = nn.Dropout(0.2)
                self.linear = nn.Linear(hidden_layer_size, output_size)
        
            def forward(self, input_seq):
                lstm_out, _ = self.lstm(input_seq)
                lstm_out = self.dropout(lstm_out)
                predictions = self.linear(lstm_out[:, -1, :])
                return predictions

        model = LSTMModel()
        return model
    
   
    def _build_autoencoder(self):
    
        class Autoencoder(nn.Module):
            def __init__(self, input_dim=10):
                super().__init__()
                self.encoder = nn.Sequential(
                    nn.Linear(input_dim, 64),
                    nn.ReLU(),
                    nn.Dropout(0.1),
                    nn.Linear(64, 32),
                    nn.ReLU(),
                    nn.Dropout(0.1)
            )
                self.decoder = nn.Sequential(
                    nn.Linear(32, 64),
                    nn.ReLU(),
                    nn.Linear(64, input_dim),
                    nn.Sigmoid()
            )
        
        def forward(self, x):
            encoded = self.encoder(x)
            decoded = self.decoder(encoded)
            return decoded

        model = Autoencoder()
        return model
    def get_db(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        """Initialize database tables"""
        with self.get_db() as conn:
            # Users table
            conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Survey tables
            conn.execute('''
                CREATE TABLE IF NOT EXISTS demographics (
                    user_id INTEGER PRIMARY KEY,
                    age_group TEXT NOT NULL,
                    gender TEXT NOT NULL,
                    employment_status TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS social_habits (
                    user_id INTEGER PRIMARY KEY,
                    relationship_status TEXT NOT NULL,
                    has_children INTEGER NOT NULL,
                    party_frequency TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS lifestyle (
                    user_id INTEGER PRIMARY KEY,
                    smokes INTEGER NOT NULL,
                    eats_out TEXT NOT NULL,
                    prefers_luxury INTEGER NOT NULL,
                    travels_frequently TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS finances (
                    user_id INTEGER PRIMARY KEY,
                    budget_management TEXT NOT NULL,
                    saves_monthly TEXT NOT NULL,
                    has_loans INTEGER NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_priorities (
                    user_id INTEGER NOT NULL,
                    priority TEXT NOT NULL,
                    PRIMARY KEY (user_id, priority),
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            # Transactions table
            conn.execute('''
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    amount REAL NOT NULL,
                    currency TEXT DEFAULT 'USD',
                    category TEXT NOT NULL,
                    subcategory TEXT,
                    date TEXT DEFAULT CURRENT_DATE,
                    importance TEXT CHECK(importance IN ('low', 'medium', 'high')),
                    description TEXT,
                    payment_method TEXT,
                    is_recurring INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            conn.commit()

    def _get_user_profile(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve user profile from database"""
        try:
            with self.get_db() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT 
                        d.age_group, d.gender, d.employment_status,
                        s.relationship_status, s.has_children, s.party_frequency,
                        l.smokes, l.eats_out, l.prefers_luxury, l.travels_frequently,
                        f.budget_management, f.saves_monthly, f.has_loans
                    FROM demographics d
                    LEFT JOIN social_habits s ON d.user_id = s.user_id
                    LEFT JOIN lifestyle l ON d.user_id = l.user_id
                    LEFT JOIN finances f ON d.user_id = f.user_id
                    WHERE d.user_id = ?
                ''', (user_id,))
                profile = cursor.fetchone()
                
                if profile:
                    # Get priorities
                    cursor.execute('SELECT priority FROM user_priorities WHERE user_id = ?', (user_id,))
                    priorities = [row['priority'] for row in cursor.fetchall()]
                    
                    profile_dict = dict(profile)
                    profile_dict['priorities'] = priorities
                    return profile_dict
                return None
        except sqlite3.Error as e:
            app.logger.error(f"Database error: {e}")
            return None

    def _extract_financial_data(self, text: str) -> Dict[str, Any]:
        """Extract financial information using NLP"""
        doc = self.nlp(text)
        tokens = [token.text.lower() for token in doc if not token.is_stop and token.text.lower() not in self.stop_words]
        
        # Extract amount
        amount = None
        for ent in doc.ents:
            if ent.label_ == "MONEY":
                try:
                    amount = float(ent.text.replace('$', '').replace(',', ''))
                    break
                except ValueError:
                    continue
        
        # Extract date (default to today)
        date = None
        for ent in doc.ents:
            if ent.label_ == "DATE":
                try:
                    date = datetime.strptime(ent.text, '%Y-%m-%d').strftime('%Y-%m-%d')
                    break
                except ValueError:
                    try:
                        date = datetime.strptime(ent.text, '%m/%d/%Y').strftime('%Y-%m-%d')
                        break
                    except ValueError:
                        continue
        
        # Extract category
        category = None
        for cat, data in CATEGORIES.items():
            if any(keyword in tokens for keyword in data["keywords"]):
                category = cat
                break
        
        return {
            "amount": amount,
            "date": date or datetime.now().strftime('%Y-%m-%d'),
            "category": category or DEFAULT_CATEGORY,
            "raw_text": text
        }

    def _enhance_with_gemini(self, text: str, extracted: Dict[str, Any], user_profile: Dict[str, Any]) -> Dict[str, Any]:
        """Use Gemini AI to enhance extracted data with context"""
        try:
            prompt = f"""
            Analyze this financial transaction message with user context:
            
            User Profile:
            - Age: {user_profile.get('age_group', 'unknown')}
            - Employment: {user_profile.get('employment_status', 'unknown')}
            - Relationship: {user_profile.get('relationship_status', 'unknown')}
            - Children: {'Yes' if user_profile.get('has_children') else 'No'}
            - Lifestyle: {user_profile.get('eats_out', 'unknown')} dining out frequency
            
            Transaction Message: "{text}"
            
            Current Extraction: {extracted}
            
            Please:
            1. Verify/correct the amount, date, and category
            2. Add importance (low/medium/high) based on:
               - User profile (e.g., parents prioritize childcare)
               - Category (e.g., rent is high importance)
            3. Suggest subcategory if applicable
            
            Return JSON with: amount, date, category, subcategory, importance
            """
            
            response = self.gemini.generate_content(prompt)
            if response.text:
                # Safely parse the JSON response
                match = re.search(r'\{.*\}', response.text, re.DOTALL)
                if match:
                    try:
                        enhanced_data = eval(match.group())
                        return {**extracted, **enhanced_data}
                    except Exception as e:
                        app.logger.error(f"Gemini response parsing error: {e}")
        except Exception as e:
            app.logger.error(f"Gemini error: {e}")
        return extracted

    def _calculate_importance(self, category: str, user_profile: Dict[str, Any]) -> str:
        """Determine importance based on category and user profile"""
        # Base importance from category weights
        cat_data = CATEGORIES.get(category, {"weight": 0.5})
        importance_score = cat_data["weight"]
        
        # Adjust based on user profile
        if user_profile.get('has_children') and category in ["Food", "Housing"]:
            importance_score += 0.2
        if user_profile.get('employment_status') == "Student" and category == "Entertainment":
            importance_score -= 0.1
        
        # Convert to low/medium/high
        if importance_score > 0.7:
            return "high"
        elif importance_score > 0.4:
            return "medium"
        return "low"

    def _store_transaction(self, user_id: int, data: Dict[str, Any]):
        """Store transaction in database"""
        try:
            with self.get_db() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO transactions (
                        user_id, amount, date, category, 
                        subcategory, importance, description
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    user_id,
                    data['amount'],
                    data['date'],
                    data['category'],
                    data.get('subcategory'),
                    data.get('importance', 'medium'),
                    data['raw_text']
                ))
                conn.commit()
                return True
        except sqlite3.Error as e:
            app.logger.error(f"Database error: {e}")
            return False

    def _generate_response(self, data: Dict[str, Any], user_profile: Dict[str, Any]) -> str:
        """Generate natural language response with personalization"""
        templates = {
            "high": "💡 Important! Recorded ${amount:.2f} for {category} on {date}. {personal_note}",
            "medium": "📝 Added ${amount:.2f} for {category}. {personal_note}",
            "low": "✓ Logged ${amount:.2f} for {category}"
        }
        
        # Add personalized note based on user profile
        personal_note = ""
        if data['category'] == "Food" and user_profile.get('eats_out') == "Daily":
            personal_note = "You eat out frequently - consider meal prepping to save money."
        elif data['category'] == "Entertainment" and user_profile.get('employment_status') == "Student":
            personal_note = "As a student, look for student discounts on entertainment."
        elif data['category'] == "Shopping" and user_profile.get('prefers_luxury'):
            personal_note = "Consider setting a monthly luxury budget to control spending."
        
        return templates.get(
            data.get('importance', 'medium'), 
            templates['medium']
        ).format(
            amount=data['amount'],
            category=data['category'],
            date=data['date'],
            personal_note=personal_note
        )

    def _get_user_transactions(self, user_id: int) -> pd.DataFrame:
        """Get user transactions as DataFrame"""
        with self.get_db() as conn:
            query = '''
                SELECT 
                    amount, 
                    category, 
                    date,
                    importance,
                    is_recurring
                FROM transactions 
                WHERE user_id = ?
                ORDER BY date
            '''
            df = pd.read_sql(query, conn, params=(user_id,))
            
            if not df.empty:
                df['date'] = pd.to_datetime(df['date'])
                df['month'] = df['date'].dt.to_period('M')
                df['day_of_week'] = df['date'].dt.day_name()
            return df

    def _segment_user(self, user_profile: Dict[str, Any], transactions: pd.DataFrame) -> str:
        """Segment user based on profile and transactions"""
        try:
            # Prepare features
            features = {
                'age': 30 if user_profile['age_group'] == '25-34' else 
                      40 if user_profile['age_group'] == '35-44' else 
                      50 if user_profile['age_group'] == '45+' else 20,
                'has_children': int(user_profile['has_children']),
                'employment': 1 if user_profile['employment_status'] in ['Full-time Job', 'Self-employed'] else 0,
                'avg_spending': transactions['amount'].mean() if not transactions.empty else 0,
                'essential_ratio': (transactions[transactions['category'].isin(['Housing', 'Food'])]['amount'].sum() / 
                                   transactions['amount'].sum()) if not transactions.empty else 0.5
            }
            
            # Convert to DataFrame
            features_df = pd.DataFrame([features])
            
            # Fit and predict (simple model)
            self.user_segment_model.fit(features_df)
            segment = self.user_segment_model.predict(features_df)[0]
            
            segments = {
                0: "Budget-Conscious Saver",
                1: "Essential Spender",
                2: "Lifestyle-Oriented",
                3: "High Earner/Investor"
            }
            
            return segments.get(segment, "Average Spender")
        except Exception as e:
            app.logger.error(f"User segmentation error: {e}")
            return "Average Spender"

    def _detect_anomalies(self, transactions: pd.DataFrame) -> Dict[str, Any]:
        """Detect anomalous transactions"""
        try:
            if transactions.empty:
                return {"anomalies": [], "message": "No transactions to analyze"}
            
            # Prepare features
            features = transactions[['amount']].copy()
            features['day_of_week'] = transactions['day_of_week'].map({
                'Monday': 1, 'Tuesday': 2, 'Wednesday': 3, 
                'Thursday': 4, 'Friday': 5, 'Saturday': 6, 'Sunday': 7
            })
            features['category'] = transactions['category'].astype('category').cat.codes
            
            # Detect anomalies
            anomalies = self.anomaly_detection_model.fit_predict(features)
            transactions['is_anomaly'] = anomalies == -1
            
            # Get top anomalies
            top_anomalies = transactions[transactions['is_anomaly']].nlargest(
                3, 'amount')[['date', 'amount', 'category']].to_dict('records')
            
            return {
                "anomalies": top_anomalies,
                "message": f"Found {len(top_anomalies)} unusual transactions" if top_anomalies else "No anomalies detected"
            }
        except Exception as e:
            app.logger.error(f"Anomaly detection error: {e}")
            return {"anomalies": [], "message": "Anomaly detection failed"}

    def _generate_spending_forecast(self, user_id: int) -> Dict[str, Any]:
    
        try:
            with self.get_db() as conn:
            # Get monthly spending data
                query = '''
                SELECT 
                    strftime('%Y-%m', date) as month,
                    SUM(amount) as total_spending
                FROM transactions
                WHERE user_id = ?
                GROUP BY strftime('%Y-%m', date)
                ORDER BY month
            '''
                df = pd.read_sql(query, conn, params=(user_id,))
            
                if len(df) < 3:
                    return {
                    "forecast": [],
                    "message": "Need at least 3 months of data for forecasting"
                }
            
            # Fit auto-ARIMA model
                model = auto_arima(
                df['total_spending'],
                start_p=1,
                start_q=1,
                max_p=3,
                max_q=3,
                m=1,  # Non-seasonal data
                d=None,  # Let model determine differencing
                seasonal=False,
                trace=False,
                error_action='ignore',
                suppress_warnings=True,
                stepwise=True
                )
            
            # Generate forecast with 95% confidence intervals
                forecast, conf_int = model.predict(
                n_periods=3,
                return_conf_int=True,
                alpha=0.05
                )
            
            # Prepare date range for forecast period
                last_date = pd.to_datetime(df['month'].iloc[-1])
                forecast_dates = pd.date_range(
                    start=last_date + pd.DateOffset(months=1),
                    periods=3,
                    freq='M'
                ).strftime('%Y-%m')
            
                return {
                    "forecast": [{
                        "month": month,
                        "amount": round(float(pred), 2),
                        "confidence_lower": round(float(conf_int[i][0]), 2),
                        "confidence_upper": round(float(conf_int[i][1]), 2)
                    } for i, (month, pred) in enumerate(zip(forecast_dates, forecast))],
                    "model_info": {
                        "order": model.order,
                        "aic": round(model.aic(), 2),
                        "used_diff": model.order[1] > 0
                    },
                    "message": "3-month ARIMA forecast generated"
                }
            
        except Exception as e:
            app.logger.error(f"Forecasting error: {e}")
            return {
                "forecast": [],
                "message": f"Forecasting failed: {str(e)}"
            }

    def _generate_advice(self, user_profile: Dict[str, Any], 
                    transactions: pd.DataFrame, 
                    segment: str,
                    anomalies: Dict[str, Any],
                    forecast: Dict[str, Any]) -> str:
    
        try:
        # Base segment advice
            segment_advice = {
            "Budget-Conscious Saver": "You're doing well with budgeting!",
            "Essential Spender": "Focus on building emergency savings first.",
            "Lifestyle-Oriented": "Watch discretionary spending for long-term goals.",
            "High Earner/Investor": "Consider tax-advantaged investment options.",
            }.get(segment, "Review monthly spending to find savings opportunities.")
        
        # Anomaly advice
            anomaly_advice = ""
            if anomalies.get('anomalies'):
                top_anomaly = anomalies['anomalies'][0]
                anomaly_advice = (
                f" Unusual spending detected: ${top_anomaly['amount']} "
                f"on {top_anomaly['category']} ({top_anomaly['date']})."
            )
        
        # Forecast advice
            forecast_advice = ""
            if forecast.get('forecast'):
                avg_forecast = sum(item['amount'] for item in forecast['forecast'])/3
                current_avg = transactions['amount'].mean()
            
                if avg_forecast > current_avg * 1.15:
                    forecast_advice = (
                    f" Expected spending increase to ${avg_forecast:.2f}/month. "
                    "Consider adjusting your budget."
                )
                elif avg_forecast < current_avg * 0.85:
                    forecast_advice = " Expected spending decrease - good time to save more."
                else:
                    forecast_advice = " Spending expected to remain stable."
        
        # Priority-based advice
            priority_advice = ""
            priorities = user_profile.get('priorities', [])
            if "Saving for the future" in priorities:
                priority_advice = " Automate savings to reach goals faster."
            elif "Investing" in priorities:
                priority_advice = " Review your asset allocation quarterly."
        
        # Combine all advice components
            full_advice = f"{segment_advice}{anomaly_advice}{forecast_advice}{priority_advice}"
        
        # Use Gemini to polish the advice
            prompt = f"""
        Based on this financial profile:
        - Age: {user_profile.get('age_group')}
        - Income: {user_profile.get('employment_status')}
        - Priorities: {', '.join(priorities)}
        - Spending Trend: {forecast.get('message', 'No forecast')}
        - Anomalies: {len(anomalies.get('anomalies', []))} detected
        
        Raw advice: {full_advice}
        
        Please refine this into 2-3 concise, actionable sentences.
        """
        
            try:
                response = self.gemini.generate_content(prompt)
                return response.text.strip() if response.text else full_advice
            except Exception as e:
                app.logger.error(f"Gemini advice refinement failed: {e}")
                return full_advice
            
        except Exception as e:
            app.logger.error(f"Advice generation error: {e}")
            return "Review your monthly statements for savings opportunities."

    def process_message(self, user_id: int, message: str) -> Dict[str, Any]:
        """Process user message and return structured response"""
        try:
            # Get user profile from survey data
            user_profile = self._get_user_profile(user_id)
            if not user_profile:
                return {
                    "status": "error",
                    "message": "User profile not found. Please complete the survey first.",
                    "redirect": "/survey.html"
                }
            
            # Check if user is asking for advice/analysis
            analysis_request = any(word in message.lower() for word in 
                                 ["advice", "analyze", "review", "how am i doing", "suggest"])
            
            if analysis_request:
                # Get user transactions
                transactions = self._get_user_transactions(user_id)
                
                # Perform analysis
                segment = self._segment_user(user_profile, transactions)
                anomalies = self._detect_anomalies(transactions)
                forecast = self._generate_spending_forecast(user_id)
                advice = self._generate_advice(user_profile, transactions, segment, anomalies, forecast)
                
                return {
                    "status": "success",
                    "analysis": {
                        "segment": segment,
                        "anomalies": anomalies,
                        "forecast": forecast,
                        "advice": advice
                    },
                    "response": f"💡 Financial Analysis:\n\n{advice}"
                }
            
            # Otherwise process as transaction
            # Initial NLP extraction
            extracted = self._extract_financial_data(message)
            
            # Enhance with Gemini if needed
            if extracted['amount'] is None or extracted['category'] == DEFAULT_CATEGORY:
                extracted = self._enhance_with_gemini(message, extracted, user_profile)
            
            # Finalize importance
            extracted['importance'] = self._calculate_importance(
                extracted['category'], 
                user_profile
            )
            
            # Store transaction
            if not self._store_transaction(user_id, extracted):
                return {
                    "status": "error",
                    "message": "Failed to save transaction. Please try again."
                }
            
            # Generate response
            return {
                "status": "success",
                "data": extracted,
                "response": self._generate_response(extracted, user_profile)
            }
            
        except Exception as e:
            app.logger.error(f"Processing error: {e}")
            return {
                "status": "error",
                "message": "Sorry, I couldn't process that. Please try again."
            }

# Initialize chatbot
chatbot = FinanceChatbot()

# API Endpoints
@app.route('/api/chat', methods=['POST'])
def chat_endpoint():
    """Main chat endpoint"""
    data = request.json
    if not data or 'user_id' not in data or 'message' not in data:
        return jsonify({
            "status": "error",
            "message": "Invalid request format"
        }), 400
    
    user_id = data['user_id']
    message = data['message'].strip()
    
    if not message:
        return jsonify({
            "status": "error",
            "message": "Empty message"
        }), 400
    
    result = chatbot.process_message(user_id, message)
    return jsonify(result)

@app.route('/api/user/<int:user_id>/profile', methods=['GET'])
def get_user_profile(user_id: int):
    """Endpoint to get user profile data"""
    profile = chatbot._get_user_profile(user_id)
    if profile:
        return jsonify({
            "status": "success",
            "profile": profile
        })
    return jsonify({
        "status": "error",
        "message": "User profile not found"
    }), 404

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "OK",
        "service": "Python Chatbot",
        "database": "Connected" if os.path.exists(DB_PATH) else "Disconnected",
        "models": {
            "user_segmentation": "KMeans",
            "spending_forecast": "ARIMA",
            "anomaly_detection": "IsolationForest"
        }
    })

@app.route('/api/survey', methods=['POST'])
def submit_survey():
    """Handle survey submission"""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'Request must be JSON'}), 400
    
    data = request.get_json()
    required_fields = [
        'ageGroup', 'gender', 'employmentStatus', 'relationshipStatus',
        'hasChildren', 'partyFrequency', 'smokes', 'eatsOut',
        'prefersLuxury', 'travelsFrequently', 'budgetManagement',
        'savesMonthly', 'hasLoans', 'priorities'
    ]
    
    if not all(field in data for field in required_fields):
        return jsonify({'success': False, 'error': 'Missing required survey fields'}), 400
    
    try:
        with chatbot.get_db() as conn:
            conn.execute("BEGIN TRANSACTION")
            
            # Insert user
            cursor = conn.cursor()
            cursor.execute("INSERT INTO users DEFAULT VALUES")
            user_id = cursor.lastrowid
            
            # Insert demographics
            cursor.execute('''
                INSERT INTO demographics 
                (user_id, age_group, gender, employment_status)
                VALUES (?, ?, ?, ?)
            ''', (
                user_id,
                data['ageGroup'],
                data['gender'],
                data['employmentStatus']
            ))
            
            # Insert social habits
            cursor.execute('''
                INSERT INTO social_habits 
                (user_id, relationship_status, has_children, party_frequency)
                VALUES (?, ?, ?, ?)
            ''', (
                user_id,
                data['relationshipStatus'],
                1 if data['hasChildren'] else 0,
                data['partyFrequency']
            ))
            
            # Insert lifestyle
            cursor.execute('''
                INSERT INTO lifestyle 
                (user_id, smokes, eats_out, prefers_luxury, travels_frequently)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                user_id,
                1 if data['smokes'] else 0,
                data['eatsOut'],
                1 if data['prefersLuxury'] else 0,
                data['travelsFrequently']
            ))
            
            # Insert finances
            cursor.execute('''
                INSERT INTO finances 
                (user_id, budget_management, saves_monthly, has_loans)
                VALUES (?, ?, ?, ?)
            ''', (
                user_id,
                data['budgetManagement'],
                data['savesMonthly'],
                1 if data['hasLoans'] else 0
            ))
            
            # Insert priorities
            for priority in data['priorities']:
                cursor.execute('''
                    INSERT INTO user_priorities 
                    (user_id, priority)
                    VALUES (?, ?)
                ''', (user_id, priority))
            
            conn.commit()
            
            return jsonify({
                'success': True,
                'userId': user_id,
                'redirect': '/index.html'  # Explicit redirect URL
            })
            
    except sqlite3.Error as e:
        if 'conn' in locals():
            conn.rollback()
        app.logger.error(f"Database error: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Database operation failed'
        }), 500
        
    except Exception as e:
        if 'conn' in locals():
            conn.rollback()
        app.logger.error(f"Unexpected error: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500

@app.route('/')
def serve_frontend():
    try:
        return send_from_directory(app.static_folder, 'index.html')
    except FileNotFoundError:
        abort(404)

@app.route('/survey.html')
def serve_survey():
    try:
        return send_from_directory(app.static_folder, 'survey.html')
    except FileNotFoundError:
        abort(404)

@app.route('/<path:filename>')
def serve_static(filename):
    if not os.path.exists(os.path.join(app.static_folder, filename)):
        abort(404)
    return send_from_directory(app.static_folder, filename)

if __name__ == '__main__':
    # Create absolute path to the folder containing app.py
    base_dir = os.path.dirname(os.path.abspath(__file__))
    app.static_folder = base_dir
    app.run(host='0.0.0.0', port=5000, debug=True)