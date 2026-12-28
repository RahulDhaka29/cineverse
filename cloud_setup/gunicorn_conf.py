import os
port = int(os.environ.get('PORT') or '7860')
if not 1 <= port <= 65535:
    raise ValueError('PORT must be 1..65535')
bind = '0.0.0.0:%d' % port
