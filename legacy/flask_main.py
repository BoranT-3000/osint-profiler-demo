from flask import Flask, render_template, request, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
import os
from dotenv import load_dotenv
from agents.orchestrator import OrchestratorAgent
from utils.logger import setup_logger

load_dotenv()
logger = setup_logger(__name__)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app)

# Initialize orchestrator
orchestrator = OrchestratorAgent()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/analyze', methods=['POST'])
def analyze():
    """Main analysis endpoint"""
    try:
        data = request.json
        target_name = data.get('name')
        
        if not target_name:
            return jsonify({'error': 'Name required'}), 400
        
        logger.info(f"Starting analysis for: {target_name}")
        
        # Run orchestrator
        result = orchestrator.run(target_name)
        
        return jsonify({
            'status': 'success',
            'profile': result
        })
        
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/status/<task_id>')
def status(task_id):
    """Check analysis status (for async processing)"""
    # TODO: Implement task queue if needed
    pass

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)