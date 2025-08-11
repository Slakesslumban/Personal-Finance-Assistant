const express = require('express');
const cors = require('cors');
const { spawn } = require('child_process');
const path = require('path');
const sqlite3 = require('sqlite3').verbose();

// Configuration
const PORT = process.env.PORT || 3001;
const PYTHON_PORT = process.env.PYTHON_PORT || 5000;
const DB_FILE = 'finance.db';

// Initialize Express app
const app = express();

// Middleware
app.use(cors());
app.use(express.json());
app.use(express.static(path.join(__dirname)));

// Database setup
const db = new sqlite3.Database(DB_FILE, sqlite3.OPEN_READWRITE | sqlite3.OPEN_CREATE, (err) => {
  if (err) {
    console.error('Database connection error:', err.message);
  } else {
    console.log('Connected to SQLite database');
    initializeDatabase();
  }
});

// Initialize database tables
function initializeDatabase() {
  db.serialize(() => {
    // Users table
    db.run(`CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )`);

    // Survey tables
    db.run(`CREATE TABLE IF NOT EXISTS demographics (
      user_id INTEGER PRIMARY KEY,
      age_group TEXT NOT NULL,
      gender TEXT NOT NULL,
      employment_status TEXT NOT NULL,
      FOREIGN KEY(user_id) REFERENCES users(id)
    )`);

    db.run(`CREATE TABLE IF NOT EXISTS social_habits (
      user_id INTEGER PRIMARY KEY,
      relationship_status TEXT NOT NULL,
      has_children INTEGER NOT NULL,
      party_frequency TEXT NOT NULL,
      FOREIGN KEY(user_id) REFERENCES users(id)
    )`);

    db.run(`CREATE TABLE IF NOT EXISTS lifestyle (
      user_id INTEGER PRIMARY KEY,
      smokes INTEGER NOT NULL,
      eats_out TEXT NOT NULL,
      prefers_luxury INTEGER NOT NULL,
      travels_frequently TEXT NOT NULL,
      FOREIGN KEY(user_id) REFERENCES users(id)
    )`);

    db.run(`CREATE TABLE IF NOT EXISTS finances (
      user_id INTEGER PRIMARY KEY,
      budget_management TEXT NOT NULL,
      saves_monthly TEXT NOT NULL,
      has_loans INTEGER NOT NULL,
      FOREIGN KEY(user_id) REFERENCES users(id)
    )`);

    // User priorities
    db.run(`CREATE TABLE IF NOT EXISTS user_priorities (
      user_id INTEGER NOT NULL,
      priority TEXT NOT NULL,
      PRIMARY KEY (user_id, priority),
      FOREIGN KEY(user_id) REFERENCES users(id)
    )`);

    // Transactions table
    db.run(`CREATE TABLE IF NOT EXISTS transactions (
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
    )`);
  });
}

// Python process management
let pythonProcess;
function startPythonBackend() {
  console.log('Starting Python chatbot backend...');
  pythonProcess = spawn('python', ['app.py'], {
    cwd: __dirname,
    stdio: ['pipe', 'pipe', 'pipe']
  });

  pythonProcess.stdout.on('data', (data) => {
    console.log(`Python stdout: ${data}`);
  });

  pythonProcess.stderr.on('data', (data) => {
    console.error(`Python stderr: ${data}`);
  });

  pythonProcess.on('close', (code) => {
    console.log(`Python process exited with code ${code}`);
    // Attempt to restart if crashed
    setTimeout(startPythonBackend, 5000);
  });
}

// Survey submission endpoint
app.post('/api/survey', async (req, res) => {
  const surveyData = req.body;
  console.log('Received survey data:', surveyData);

  // Validate required fields
  const requiredFields = [
    'ageGroup', 'gender', 'employmentStatus', 'relationshipStatus',
    'hasChildren', 'partyFrequency', 'smokes', 'eatsOut',
    'prefersLuxury', 'travelsFrequently', 'budgetManagement',
    'savesMonthly', 'hasLoans', 'priorities'
  ];

  if (!requiredFields.every(field => field in surveyData)) {
    return res.status(400).json({ 
      success: false,
      error: 'Missing required survey fields' 
    });
  }

  try {
    // Insert user and get user_id
    const userId = await new Promise((resolve, reject) => {
      db.run('INSERT INTO users DEFAULT VALUES', function(err) {
        if (err) return reject(err);
        resolve(this.lastID);
      });
    });

    // Prepare all insert statements
    const inserts = [
      // Demographics
      [`INSERT INTO demographics VALUES (?, ?, ?, ?)`, 
       [userId, surveyData.ageGroup, surveyData.gender, surveyData.employmentStatus]],
      
      // Social habits
      [`INSERT INTO social_habits VALUES (?, ?, ?, ?)`, 
       [userId, surveyData.relationshipStatus, surveyData.hasChildren ? 1 : 0, surveyData.partyFrequency]],
      
      // Lifestyle
      [`INSERT INTO lifestyle VALUES (?, ?, ?, ?, ?)`,
       [userId, surveyData.smokes ? 1 : 0, surveyData.eatsOut, surveyData.prefersLuxury ? 1 : 0, surveyData.travelsFrequently]],
      
      // Finances
      [`INSERT INTO finances VALUES (?, ?, ?, ?)`,
       [userId, surveyData.budgetManagement, surveyData.savesMonthly, surveyData.hasLoans ? 1 : 0]]
    ];

    // Priorities (multiple entries)
    const priorityInserts = surveyData.priorities.map(priority => (
      [`INSERT INTO user_priorities VALUES (?, ?)`, [userId, priority]]
    ));

    // Execute all inserts in a transaction
    await new Promise((resolve, reject) => {
      db.serialize(() => {
        db.run('BEGIN TRANSACTION');
        
        const executeInsert = (sql, params) => {
          return new Promise((res, rej) => {
            db.run(sql, params, function(err) {
              if (err) rej(err);
              else res();
            });
          });
        };

        Promise.all([
          ...inserts.map(([sql, params]) => executeInsert(sql, params)),
          ...priorityInserts.map(([sql, params]) => executeInsert(sql, params))
        ])
          .then(() => {
            db.run('COMMIT', (err) => {
              if (err) reject(err);
              else resolve();
            });
          })
          .catch(err => {
            db.run('ROLLBACK');
            reject(err);
          });
      });
    });

    res.json({ 
      success: true, 
      userId,
      redirect: '/index.html',
      message: 'Survey data saved successfully'
    });
  } catch (error) {
    console.error('Survey submission error:', error);
    res.status(500).json({ 
      success: false,
      error: 'Failed to save survey data',
      details: error.message
    });
  }
});

// Get user profile endpoint
app.get('/api/user/:id/profile', (req, res) => {
  const userId = req.params.id;
  
  db.get(`
    SELECT 
      d.age_group as ageGroup,
      d.gender,
      d.employment_status as employmentStatus,
      s.relationship_status as relationshipStatus,
      s.has_children as hasChildren,
      s.party_frequency as partyFrequency,
      l.smokes,
      l.eats_out as eatsOut,
      l.prefers_luxury as prefersLuxury,
      l.travels_frequently as travelsFrequently,
      f.budget_management as budgetManagement,
      f.saves_monthly as savesMonthly,
      f.has_loans as hasLoans
    FROM demographics d
    JOIN social_habits s ON d.user_id = s.user_id
    JOIN lifestyle l ON d.user_id = l.user_id
    JOIN finances f ON d.user_id = f.user_id
    WHERE d.user_id = ?
  `, [userId], (err, row) => {
    if (err) {
      return res.status(500).json({ 
        status: 'error',
        error: 'Database error',
        details: err.message 
      });
    }
    if (!row) {
      return res.status(404).json({ 
        status: 'error',
        error: 'User not found' 
      });
    }

    // Convert to boolean where needed
    row.hasChildren = Boolean(row.hasChildren);
    row.smokes = Boolean(row.smokes);
    row.prefersLuxury = Boolean(row.prefersLuxury);
    row.hasLoans = Boolean(row.hasLoans);

    // Get priorities
    db.all('SELECT priority FROM user_priorities WHERE user_id = ?', [userId], (err, priorities) => {
      if (err) {
        return res.status(500).json({ 
          status: 'error',
          error: 'Database error',
          details: err.message 
        });
      }

      row.priorities = priorities.map(p => p.priority);
      res.json({
        status: 'success',
        profile: row
      });
    });
  });
});

// Chat endpoint - using native fetch (Node.js 18+)
app.post('/api/chat', async (req, res) => {
  try {
    const userId = req.body.user_id;
    const message = req.body.message;
    
    if (!userId || !message) {
      return res.status(400).json({
        status: 'error',
        message: 'Missing user_id or message'
      });
    }

    // First check if user exists and completed survey
    const userExists = await new Promise((resolve) => {
      db.get('SELECT 1 FROM demographics WHERE user_id = ?', [userId], (err, row) => {
        resolve(!!row);
      });
    });

    if (!userExists) {
      return res.status(403).json({
        status: 'error',
        message: 'Please complete the survey first',
        redirect: '/survey.html'
      });
    }

    // Forward to Python chatbot using native fetch
    const response = await fetch(`http://localhost:${PYTHON_PORT}/api/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(req.body)
    });

    if (!response.ok) {
      throw new Error(`Python backend responded with status ${response.status}`);
    }

    const data = await response.json();
    
    // Store transaction in SQLite if successful
    if (data.status === 'success' && data.data) {
      const tx = data.data;
      db.run(
        `INSERT INTO transactions (
          user_id, amount, currency, category, 
          subcategory, date, importance, description
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
        [
          userId,
          tx.amount,
          'USD',
          tx.category,
          tx.subcategory || null,
          tx.date || new Date().toISOString().split('T')[0],
          tx.importance || 'medium',
          tx.description || tx.raw_text || ''
        ]
      );
    }

    res.json(data);
  } catch (error) {
    console.error('Chat proxy error:', error);
    res.status(502).json({
      status: 'error',
      message: 'Chatbot service unavailable',
      error: error.message
    });
  }
});

// Health check endpoint
app.get('/api/health', (req, res) => {
  res.json({
    status: 'OK',
    services: {
      node: 'running',
      python: pythonProcess ? 'running' : 'down'
    },
    database: 'connected'
  });
});

// Serve frontend files
app.get('/', (req, res) => {
  res.sendFile(path.join(__dirname, 'index.html'));
});

app.get('/survey.html', (req, res) => {
  res.sendFile(path.join(__dirname, 'survey.html'));
});

// Start servers
app.listen(PORT, () => {
  console.log(`Node.js server running on http://localhost:${PORT}`);
  startPythonBackend();
});

// Cleanup
process.on('SIGINT', () => {
  console.log('Shutting down servers...');
  db.close();
  if (pythonProcess) pythonProcess.kill();
  process.exit();
});