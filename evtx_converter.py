import os
import json
import pandas as pd
from evtx import PyEvtxParser
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def flatten_dict(d, parent_key='', sep='_'):
    """Flattens a nested dictionary."""
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        elif isinstance(v, list):
            # For lists (like multiple Data elements), handle them as indexed items
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    items.extend(flatten_dict(item, f"{new_key}_{i}", sep=sep).items())
                else:
                    items.append((f"{new_key}_{i}", item))
        else:
            items.append((new_key, v))
    return dict(items)

def clean_value(item):
    """Extracts the actual value from complex evtx-json structures (e.g. dicts with #text)."""
    if isinstance(item, dict):
        return item.get('#text', item)
    return item

def parse_evtx(file_path):
    """Parses an EVTX file using JSON output and returns a list of dictionaries."""
    records = []
    try:
        parser = PyEvtxParser(file_path)
        for record in parser.records_json():
            try:
                # The record itself is a dict containing 'data' (JSON string)
                if isinstance(record, dict) and 'data' in record:
                    event_json = json.loads(record['data'])
                    
                    # Extract the core Event structure
                    event = event_json.get('Event', {})
                    
                    # Extract System and EventData
                    system = event.get('System', {})
                    event_data = event.get('EventData', {})
                    
                    # Build record dictionary with cleaned values
                    row = {
                        'EventID': clean_value(system.get('EventID')),
                        'TimeCreated': system.get('TimeCreated', {}).get('#SystemTime'),
                        'Provider': clean_value(system.get('Provider', {}).get('#Name')),
                        'Level': clean_value(system.get('Level')),
                        'Channel': clean_value(system.get('Channel')),
                        'Computer': clean_value(system.get('Computer')),
                    }
                    
                    # Flatten and add EventData
                    if event_data:
                        flat_data = flatten_dict(event_data, parent_key='Data')
                        # Clean each value 
                        cleaned_flat_data = {k: clean_value(v) for k, v in flat_data.items()}
                        row.update(cleaned_flat_data)
                    
                    # Add any remaining System fields that might be useful
                    # but avoid overwriting the ones we already extracted
                    for k, v in system.items():
                        if k not in ['EventID', 'TimeCreated', 'Provider', 'Level', 'Channel', 'Computer']:
                            if isinstance(v, dict):
                                row.update(flatten_dict(v, parent_key=f"System_{k}"))
                            else:
                                row[f"System_{k}"] = v

                    records.append(row)
            except Exception as e:
                # Silently skip individual record errors
                continue
    except Exception as e:
        logging.error(f"Error processing EVTX file {file_path}: {e}")
    
    return records

def main():
    data_dir = 'data'
    if not os.path.exists(data_dir):
        logging.error(f"Directory '{data_dir}' not found. Please create it and place .evtx files inside.")
        return

    evtx_files = [f for f in os.listdir(data_dir) if f.endswith('.evtx')]
    if not evtx_files:
        logging.info("No .evtx files found in 'data/' folder.")
        return

    for evtx_file in evtx_files:
        evtx_path = os.path.join(data_dir, evtx_file)
        logging.info(f"Processing {evtx_file}...")
        
        records = parse_evtx(evtx_path)
        if records:
            logging.info(f"Converting {len(records)} records to Excel...")
            # Use chunks if records are too many, but for now simple DF
            df = pd.DataFrame(records)
            
            # Final output filename
            output_file = evtx_file.replace('.evtx', '.xlsx')
            df.to_excel(output_file, index=False)
            logging.info(f"Successfully created: {output_file}")
        else:
            logging.warning(f"No records found in {evtx_file}.")

if __name__ == "__main__":
    main()
