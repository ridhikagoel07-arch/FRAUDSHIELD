"""Paginated, escaped PDF rendering from immutable report snapshots."""
from io import BytesIO
from datetime import datetime,timezone,timedelta
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_RIGHT
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
def local_time(value):
    return datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(timezone(timedelta(hours=5,minutes=30))).strftime('%d %b %Y, %H:%M IST')
INK=colors.HexColor('#2e3d31');MUTED=colors.HexColor('#727e68');GREEN=colors.HexColor('#35583d');LINE=colors.HexColor('#e0e6d7');PALE=colors.HexColor('#f1f4ea')

def render_pdf(report):
    buf=BytesIO();snapshot=report.snapshot
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='EditorialTitle',fontName='Times-Roman',fontSize=29,leading=33,textColor=INK,spaceAfter=15))
    styles.add(ParagraphStyle(name='Deck',fontName='Helvetica',fontSize=10,leading=16,textColor=MUTED,spaceAfter=12))
    styles.add(ParagraphStyle(name='Section',fontName='Helvetica-Bold',fontSize=11,leading=15,textColor=GREEN,spaceBefore=17,spaceAfter=9,keepWithNext=True))
    styles.add(ParagraphStyle(name='Copy',fontName='Helvetica',fontSize=9,leading=14,textColor=INK,spaceAfter=8))
    styles.add(ParagraphStyle(name='Cell',fontName='Helvetica',fontSize=8,leading=11,textColor=INK))
    styles.add(ParagraphStyle(name='Tiny',fontName='Helvetica',fontSize=7,leading=11,textColor=MUTED,spaceAfter=5))
    def p(value,style='Copy'):return Paragraph(escape(str(value)).replace('\n','<br/>'),styles[style])
    def section(title):story.append(p(title,'Section'))
    def table(headers,rows,widths):
        content=[[p(v,'Cell') for v in row] for row in [headers]+rows]
        t=Table(content,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PALE),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.7,LINE),('LINEBELOW',(0,1),(-1,-1),.4,LINE),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]));story.append(t)
    title='Executive fraud summary' if report.kind=='executive' else 'Transaction investigation'
    story=[p('FRAUDSHIELD / FINANCIAL RISK INTELLIGENCE','Tiny'),Spacer(1,12),p(title,'EditorialTitle'),p('Synthetic demo workspace. Generated '+local_time(snapshot['generated_at'])+'.','Deck')]
    if report.kind=='executive':
        m=snapshot['metrics'];scope=snapshot['scope']
        story.append(p(f"Reporting period: {local_time(scope['start'])} to {local_time(scope['end'])} ({scope['days']} days).",'Tiny'))
        section('Executive assessment');story.append(p(snapshot['summary']))
        table(['Metric','Observed value'],[['Payments evaluated',m['total_transactions']],['Flagged for review',f"{m['flagged_transactions']} ({m['flagged_rate']}%)"],['Critical review scores',m['critical_transactions']],['Open investigations',m['open_investigations']],['Confirmed demo outcomes',m['confirmed_outcomes']],['Cleared demo outcomes',m['cleared_outcomes']],['Awaiting outcome',m['unresolved_flagged']],['Flagged exposure by currency','; '.join(f'{k} {v:,.2f}' for k,v in m['exposure_by_currency'].items()) or 'None']],[235,280])
        section('Observed intelligence')
        for insight in snapshot['insights']:story.extend([p(insight['title'],'Section'),p(insight['detail'])])
        section('Review priorities')
        rows=[[t['tx_id'],f"{t['currency']} {t['amount']:,.2f}",str(t['risk_score'])+'/100',t['case_status'],t['assigned_to']] for t in snapshot['priorities']]
        table(['Payment','Amount','Risk','Case state','Assigned analyst'],rows or [['No unresolved flagged payments','','','','']],[116,112,54,100,133])
        section('Frequent signals')
        table(['Observed signal','Flagged payments'],[[x['signal'],x['count']] for x in snapshot['signal_patterns']] or [['No flagged signals',0]],[380,135])
        section('Scope and limitations')
        for line in snapshot['limitations']:story.append(p(line,'Tiny'))
    else:
        tx=snapshot['transaction'];a=tx['analysis']
        table(['Payment detail','Saved value'],[['Transaction',tx['tx_id']],['Customer reference',tx['customer_id']],['Amount',f"{tx['currency']} {tx['amount']:,.2f}"],['Merchant',tx['merchant']],['Payment / usual city',f"{tx['location_city']} / {tx['home_city']}"],['Payment time',local_time(tx['timestamp'])],['Review score',f"{tx['risk_score']}/100 ({tx['risk_level']})"],['Case status / analyst',f"{tx['case_status']} / {tx['assigned_to']}"]],[175,340])
        section('Fraud transaction explanation');story.append(p(a['summary']))
        story.append(p(f"Source: {a['source']} | Model: {a['model_version']} | Fingerprint: {a['model_fingerprint']}",'Tiny'))
        section('Recommended action');action=a['recommended_action'];story.extend([p(action['title']),p(action['rationale'])])
        for i,line in enumerate(action['steps'],1):story.append(p(f'{i}. {line}'))
        section('Observed evidence')
        for item in a['evidence']:story.append(KeepTogether([p(item['id']+' / '+item['title'],'Section'),p(item['observed']),p('Review step: '+item['recommended_check'],'Tiny')]))
        if not a['evidence']:story.append(p('No configured behaviour thresholds were crossed.'))
        section('Combined score contributions')
        table(['Component','Score','Weight','Weighted points'],[[c['label'],f"{c['score']:.2f}",f"{c['weight']*100:.0f}%",f"{c['weighted_points']:.2f}"] for c in a['components']],[220,90,90,115])
        section('XGBoost feature contributions')
        story.append(p(a['contribution_units'],'Tiny'))
        table(['Feature','Observed input','Contribution'],[[x['label'],x['value'],f"{x['contribution']:+.4f}"] for x in a['contributions']],[270,110,135])
        story.append(p(f"Bias {a['shap_bias']:+.4f}; raw margin {a['raw_margin']:+.4f}. Bias plus feature contributions reconstructs the raw margin.",'Tiny'))
        section('Sensitivity scenarios')
        table(['Single changed input','Original','Simulated'],[[x['scenario'],x['original_score'],x['simulated_score']] for x in a['what_if']] or [['No active deviations',a['score'],a['score']]],[335,90,90])
        story.append(p('Each scenario changes one input. These are model sensitivities, not causal predictions or guarantees.','Tiny'))
        section('Saved investigation timeline')
        for e in snapshot['events']:story.append(KeepTogether([p(f"{local_time(e['timestamp'])} / {e['status']} / {e['analyst']}",'Tiny'),p(e['note'] or 'Case state updated.')]))
        if not snapshot['events']:story.append(p('No analyst updates had been saved when this report was generated.'))
        section('Limitations')
        for line in a['limitations']:story.append(p(line,'Tiny'))
    def decorate(canvas,doc):
        canvas.saveState();canvas.setStrokeColor(LINE);canvas.line(40,37,555,37);canvas.setFillColor(MUTED);canvas.setFont('Helvetica',7);canvas.drawString(40,24,'FraudShield / Snapshot '+report.id[:8]);canvas.drawRightString(555,24,f'Page {doc.page}');canvas.restoreState()
    doc=SimpleDocTemplate(buf,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=42,bottomMargin=54,title=title,author='FraudShield')
    doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
    return buf.getvalue()
