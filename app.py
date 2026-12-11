import logging
from decimal import Decimal, InvalidOperation
from time import perf_counter

from flask import Flask, g, jsonify, request

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024
app.logger.setLevel(logging.INFO)
FIELDS = ('case_id', 'amount_gbp', 'transaction_channel', 'review_status')


@app.get('/health')
def health():
    return jsonify(status='ok')


@app.post('/cases/check')
def check_case():
    g.case_check_started_at = perf_counter()
    app.logger.info('case_check started')
    case = request.get_json(silent=True)
    if not isinstance(case, dict):
        return jsonify(error='Send one JSON object with Content-Type application/json.'), 400

    missing = []
    for field in FIELDS:
        value = case.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(field)
            continue
        if field == 'amount_gbp':
            try:
                amount = Decimal(str(value))
            except InvalidOperation:
                return jsonify(error='amount_gbp must be a positive number.'), 400
            if not amount.is_finite() or amount <= 0:
                return jsonify(error='amount_gbp must be a positive number.'), 400
        elif not isinstance(value, str):
            return jsonify(error=f'{field} must be text.'), 400

    outcome = 'missing_evidence' if missing else 'ready_for_review'
    g.case_check_outcome = outcome
    return jsonify(
        case_id=case.get('case_id'),
        status=outcome,
        missing_fields=missing,
        reason='Required fields are missing.' if missing else 'All required fields are present.',
    )


@app.after_request
def log_case_check(response):
    started_at = g.get('case_check_started_at')
    if started_at is not None:
        app.logger.info(
            'case_check finished http_status=%d outcome=%s duration_ms=%.3f',
            response.status_code,
            g.get('case_check_outcome', 'request_error'),
            (perf_counter() - started_at) * 1000,
        )
    return response
