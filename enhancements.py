"""Enhancement utilities for Phase 2 features."""

import csv
from io import StringIO, BytesIO
from datetime import datetime
import pandas as pd
from flask import Response, stream_with_context

from models import Sample, User, db


def search_samples(query=None, status=None, location=None, date_from=None, date_to=None, sealer_id=None):
    """
    Advanced sample search with multiple filters.
    
    Args:
        query: Search text for product_code, engineering_id, batch_code
        status: Filter by status
        location: Filter by location
        date_from: Filter samples sealed on or after this date
        date_to: Filter samples sealed on or before this date
        sealer_id: Filter by sealer user ID
    """
    q = Sample.query
    
    if query:
        search_filter = (
            Sample.product_code.ilike(f'%{query}%') |
            Sample.engineering_id.ilike(f'%{query}%') |
            Sample.batch_code.ilike(f'%{query}%')
        )
        q = q.filter(search_filter)
    
    if status:
        q = q.filter_by(status=status)
    
    if location:
        q = q.filter_by(current_location=location)
    
    if date_from:
        q = q.filter(Sample.seal_sample_date >= date_from)
    
    if date_to:
        q = q.filter(Sample.seal_sample_date <= date_to)
    
    if sealer_id:
        q = q.filter_by(sealed_by=sealer_id)
    
    return q.order_by(Sample.created_at.desc()).all()


def export_samples_to_csv():
    """Export all samples to CSV string."""
    output = StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow([
        'ID', 'Product Code', 'Suffix', 'Full Code', 'Engineering ID',
        'Batch Code', 'Seal Date', 'Sealed By', 'Status', 'Location',
        'Artwork Revision', 'Manual Revision', 'Reviewed By', 
        'Reviewed At', 'Factory Comments', 'Office Comments'
    ])
    
    for sample in Sample.query.order_by(Sample.created_at.desc()).all():
        writer.writerow([
            sample.id,
            sample.product_code,
            sample.product_suffix,
            sample.get_full_product_code(),
            sample.engineering_id,
            sample.batch_code,
            sample.seal_sample_date.strftime('%Y-%m-%d'),
            sample.sealer.username if sample.sealer else '',
            sample.status.replace('_', ' ').title(),
            sample.current_location.title(),
            sample.artwork_revision_id or '',
            sample.manual_revision_id or '',
            sample.reviewer.username if sample.reviewer else '',
            sample.reviewed_at.strftime('%Y-%m-%d %H:%M') if sample.reviewed_at else '',
            sample.factory_comments or '',
            sample.office_comments or ''
        ])
    
    output.seek(0)
    return output.getvalue()


def export_samples_to_excel():
    """Export all samples to Excel bytes."""
    data = []
    
    for sample in Sample.query.order_by(Sample.created_at.desc()).all():
        data.append({
            'ID': sample.id,
            'Product Code': sample.product_code,
            'Suffix': sample.product_suffix,
            'Full Code': sample.get_full_product_code(),
            'Engineering ID': sample.engineering_id,
            'Batch Code': sample.batch_code,
            'Seal Date': sample.seal_sample_date.strftime('%Y-%m-%d'),
            'Sealed By': sample.sealer.username if sample.sealer else '',
            'Status': sample.status.replace('_', ' ').title(),
            'Location': sample.current_location.title(),
            'Artwork Revision': sample.artwork_revision_id or '',
            'Manual Revision': sample.manual_revision_id or '',
            'Reviewed By': sample.reviewer.username if sample.reviewer else '',
            'Reviewed At': sample.reviewed_at.strftime('%Y-%m-%d %H:%M') if sample.reviewed_at else '',
            'Factory Comments': sample.factory_comments or '',
            'Office Comments': sample.office_comments or ''
        })
    
    df = pd.DataFrame(data)
    
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Samples', index=False)
        
        # Auto-adjust column widths
        worksheet = writer.sheets['Samples']
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    max_length = max(max_length, len(str(cell.value)))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width
    
    output.seek(0)
    return output.getvalue()


def generate_search_csv_response():
    """Generate Flask CSV response for download."""
    csv_data = export_samples_to_csv()
    response = Response(csv_data, mimetype='text/csv')
    response.headers['Content-Disposition'] = 'attachment; filename=samples.csv'
    return response


def generate_search_excel_response():
    """Generate Flask Excel response for download."""
    excel_data = export_samples_to_excel()
    response = Response(excel_data, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response.headers['Content-Disposition'] = 'attachment; filename=samples.xlsx'
    return response
