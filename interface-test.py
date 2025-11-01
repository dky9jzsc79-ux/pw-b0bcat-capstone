
import dash
from dash import dcc, html
from dash.dependencies import Input, Output, State
import plotly.graph_objects as go
import numpy as np
import json
import os
from pathlib import Path

# Initialize the Dash app for the Interface subsystem
app = dash.Dash(__name__)

# Load default configuration
DEFAULTS_PATH = 'Defaults.json'
PARAMS_PATH = 'params.json'

def load_config():
    """Load configuration from params.json if it exists, otherwise from Defaults.json"""
    if os.path.exists(PARAMS_PATH):
        with open(PARAMS_PATH, 'r') as f:
            return json.load(f)
    else:
        with open(DEFAULTS_PATH, 'r') as f:
            return json.load(f)

def save_params(config):
    """Save current parameters to params.json"""
    with open(PARAMS_PATH, 'w') as f:
        json.dump(config, f, indent=4)

# Load initial configuration
config = load_config()

# App layout
app.layout = html.Div([
    html.H1("Interface - Parameter Control", 
            style={'textAlign': 'center', 'color': '#2c3e50'}),
    
    html.Div([
        html.H3("Pipeline Parameters", style={'color': '#34495e'}),
        
        # DBSCAN eps parameter
        html.Div([
            html.Label("DBSCAN eps (neighborhood radius)", 
                      style={'fontWeight': 'bold', 'marginTop': '20px'}),
            html.Div(id='eps-value-display', 
                    style={'color': '#e74c3c', 'fontSize': '18px', 'marginBottom': '10px'}),
            dcc.Slider(
                id='eps-slider',
                min=0.01,
                max=2.0,
                step=0.01,
                value=config['dbscan']['eps'],
                marks={i/10: f'{i/10:.1f}' for i in range(0, 21, 5)},
                tooltip={"placement": "bottom", "always_visible": False}
            ),
        ]),
        
        # DBSCAN min_points parameter
        html.Div([
            html.Label("DBSCAN min_points (min cluster size)", 
                      style={'fontWeight': 'bold', 'marginTop': '20px'}),
            html.Div(id='min-points-value-display', 
                    style={'color': '#e74c3c', 'fontSize': '18px', 'marginBottom': '10px'}),
            dcc.Slider(
                id='min-points-slider',
                min=2,
                max=50,
                step=1,
                value=config['dbscan']['min_points'],
                marks={i: str(i) for i in range(0, 51, 10)},
                tooltip={"placement": "bottom", "always_visible": False}
            ),
        ]),
        
        # RANSAC distance_threshold parameter
        html.Div([
            html.Label("RANSAC distance_threshold (inlier distance)", 
                      style={'fontWeight': 'bold', 'marginTop': '20px'}),
            html.Div(id='distance-threshold-value-display', 
                    style={'color': '#e74c3c', 'fontSize': '18px', 'marginBottom': '10px'}),
            dcc.Slider(
                id='distance-threshold-slider',
                min=0.001,
                max=0.1,
                step=0.001,
                value=config['ransac']['distance_threshold'],
                marks={i/100: f'{i/100:.2f}' for i in range(0, 11, 2)},
                tooltip={"placement": "bottom", "always_visible": False}
            ),
        ]),
        
        # Save button and status
        html.Div([
            html.Button('Save Parameters to params.json', 
                       id='save-button', 
                       n_clicks=0,
                       style={
                           'marginTop': '30px',
                           'padding': '15px 30px',
                           'fontSize': '16px',
                           'backgroundColor': '#27ae60',
                           'color': 'white',
                           'border': 'none',
                           'borderRadius': '5px',
                           'cursor': 'pointer'
                       }),
            html.Div(id='save-status', 
                    style={'marginTop': '10px', 'fontSize': '14px', 'color': '#27ae60'})
        ]),
        
        # Reset button
        html.Button('Reset to Defaults', 
                   id='reset-button', 
                   n_clicks=0,
                   style={
                       'marginTop': '10px',
                       'padding': '10px 20px',
                       'fontSize': '14px',
                       'backgroundColor': '#e67e22',
                       'color': 'white',
                       'border': 'none',
                       'borderRadius': '5px',
                       'cursor': 'pointer'
                   }),
        
    ], style={
        'width': '45%', 
        'display': 'inline-block', 
        'verticalAlign': 'top',
        'padding': '20px',
        'backgroundColor': '#ecf0f1',
        'borderRadius': '10px',
        'margin': '10px'
    }),
    
    html.Div([
        html.H3("Current Configuration", style={'color': '#34495e'}),
        html.Pre(id='config-display', 
                style={
                    'backgroundColor': '#2c3e50',
                    'color': '#ecf0f1',
                    'padding': '20px',
                    'borderRadius': '5px',
                    'fontSize': '12px',
                    'fontFamily': 'monospace',
                    'overflowX': 'auto'
                })
    ], style={
        'width': '45%', 
        'display': 'inline-block',
        'verticalAlign': 'top',
        'padding': '20px',
        'margin': '10px'
    }),
])


# Callback to update parameter value displays
@app.callback(
    [Output('eps-value-display', 'children'),
     Output('min-points-value-display', 'children'),
     Output('distance-threshold-value-display', 'children')],
    [Input('eps-slider', 'value'),
     Input('min-points-slider', 'value'),
     Input('distance-threshold-slider', 'value')]
)
def update_value_displays(eps, min_points, distance_threshold):
    return (
        f"Current value: {eps:.3f}",
        f"Current value: {min_points}",
        f"Current value: {distance_threshold:.4f}"
    )

# Callback to update configuration display
@app.callback(
    Output('config-display', 'children'),
    [Input('eps-slider', 'value'),
     Input('min-points-slider', 'value'),
     Input('distance-threshold-slider', 'value')]
)
def update_config_display(eps, min_points, distance_threshold):
    # Create updated config
    updated_config = load_config()
    updated_config['dbscan']['eps'] = eps
    updated_config['dbscan']['min_points'] = min_points
    updated_config['ransac']['distance_threshold'] = distance_threshold
    
    return json.dumps(updated_config, indent=4)

# Callback to save parameters
@app.callback(
    Output('save-status', 'children'),
    [Input('save-button', 'n_clicks')],
    [State('eps-slider', 'value'),
     State('min-points-slider', 'value'),
     State('distance-threshold-slider', 'value')]
)
def save_parameters(n_clicks, eps, min_points, distance_threshold):
    if n_clicks > 0:
        # Load current config and update values
        updated_config = load_config()
        updated_config['dbscan']['eps'] = eps
        updated_config['dbscan']['min_points'] = min_points
        updated_config['ransac']['distance_threshold'] = distance_threshold
        
        # Save to params.json
        save_params(updated_config)
        
        return f"✓ Parameters saved to {PARAMS_PATH} at {n_clicks} click(s)"
    return ""

# Callback to reset to defaults
@app.callback(
    [Output('eps-slider', 'value'),
     Output('min-points-slider', 'value'),
     Output('distance-threshold-slider', 'value')],
    [Input('reset-button', 'n_clicks')]
)
def reset_to_defaults(n_clicks):
    if n_clicks > 0:
        # Load defaults
        with open(DEFAULTS_PATH, 'r') as f:
            defaults = json.load(f)
        
        return (
            defaults['dbscan']['eps'],
            defaults['dbscan']['min_points'],
            defaults['ransac']['distance_threshold']
        )
    
    # Return current values if not clicked
    current = load_config()
    return (
        current['dbscan']['eps'],
        current['dbscan']['min_points'],
        current['ransac']['distance_threshold']
    )

# Run the app
if __name__ == '__main__':
    print("Starting Interface subsystem...")
    print("Access at http://127.0.0.1:8050/")
    app.run(debug=True, host='127.0.0.1', port=8050)
