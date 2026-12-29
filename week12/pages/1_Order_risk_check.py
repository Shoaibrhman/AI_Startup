import os
import sys
from urllib.parse import quote

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from risk import check, phone, prepare  # noqa: E402

st.title('Order risk check')

try:
    locked = bool(st.secrets['APP_ACCESS_CODE'])
except Exception:
    locked = False
if locked and not st.session_state.get('access_ok'):
    st.warning('Enter the access code on the main page first.')
    st.stop()

file = st.file_uploader('Customer order history (CSV or Excel)', type=['csv', 'xlsx'])
if not file:
    st.info('Upload a file with: name, phone, email, address, status, reason. One row per past order.')
    st.stop()
read = pd.read_csv if file.name.endswith('.csv') else pd.read_excel
df = prepare(read(file, dtype=str))
if not df['_status'].ne('').any():
    st.warning('No status column found, so past behaviour cannot be judged.')

name = st.text_input('Customer name')
ph = st.text_input('Contact number')
email = st.text_input('Email (optional)')
address = st.text_area('Delivery address')
value = st.number_input('Order value (PKR)', min_value=0, step=500)

if st.button('Check order', type='primary'):
    st.session_state.order = (name, ph, email, address, value)
if 'order' not in st.session_state:
    st.stop()

name, ph, email, address, value = st.session_state.order
level, score, why, past = check(df, name, ph, email, address, value)
show = {'OK': st.success, 'Medium risk': st.warning, 'Risky': st.error}[level]
show(f'{level}: score {score} of 100')
for reason in why:
    st.write('- ' + reason)

st.subheader('Previous history')
if past.empty:
    st.write('No earlier orders for this customer.')
else:
    st.dataframe(past[[c for c in past.columns if not c.startswith('_')]], hide_index=True)

steps = {'OK': 'Send a short confirmation, then dispatch.',
         'Medium risk': 'Send confirmation. Dispatch only after the customer replies YES.',
         'Risky': 'Hold the order. Confirm by message and phone call, and ask for an advance payment.'}
st.subheader('Next step')
st.write(steps[level])

msg = (f'Assalam o Alaikum {name}, we received your Cash on Delivery order of PKR {value:,}. '
       f'Delivery address: {address}. Reply YES to confirm or send the correct address.')
if level == 'Risky':
    msg += ' Our team will also call you. A small advance payment may be needed before dispatch.'
msg = st.text_area('Message (edit before sending)', msg, key=f'msg_{level}_{ph}_{value}_{address}')

number = phone(ph)
if number:
    st.link_button('Open in WhatsApp', f'https://wa.me/{number}?text={quote(msg)}')
    st.link_button('Open as SMS (phone)', f'sms:+{number}?body={quote(msg)}')
else:
    st.error('Fix the phone number before sending a message.')

reply = st.selectbox('Customer reply', ['Waiting', 'Confirmed', 'Changed address', 'Said no', 'No reply'])
st.write({'Waiting': 'Keep the order on hold until there is a reply.',
          'Confirmed': 'Collect the advance, then dispatch.' if level == 'Risky' else 'Dispatch.',
          'Changed address': 'Update the address and check the order again.',
          'Said no': 'Cancel the order and record it as cancelled.',
          'No reply': 'Call once. If there is still no answer, do not dispatch.'}[reply])
