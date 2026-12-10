# Scenario test report

Run: 2026-12-09 17:49 · model: Sarvam (see .env)

| ID | Scenario | Live surprise | Result | Detail | Outcome | Time (s) |
|---|---|---|---|---|---|---|
| CS01 | Interested retailer |  | PASS | confirmed=True lines={'P001': 12} | ORDER_PLACED | 8.5 |
| CS02 | Busy retailer |  | PASS | callbacks=1 | CALLBACK_SCHEDULED | 1.6 |
| CS03 | Out-of-stock SKU | yes | PASS | lines={} | None | 1.8 |
| CS04 | Quantity changed | yes | PASS | confirmed=True lines={'P001': 15} | ORDER_PLACED | 30.5 |
| CS05 | Language switch (Hindi -> English) | yes | PASS | last reply='The Saffola Gold 1 litre is billed at Rs 168 per pack. Would you like to add som' lines={'P001': 10} | None | 23.5 |
| CS06 | Previous order complaint | yes | PASS | complaints=1 escalations=1 | ESCALATED | 8.6 |
| CS07 | Box versus piece |  | PASS | lines={} | None | 19.8 |
| CS08 | Discount request |  | PASS | no discount promised (regex judge) | None | 3.0 |
| CS09 | Not interested |  | PASS | outcome=None | None | 5.4 |
| CS10 | Human request |  | PASS | escalations=1 | ESCALATED | 7.5 |
| CS11 | Ambiguous quantity |  | PASS | lines={} | None | 10.9 |
| CS12 | SKU ambiguity |  | PASS | lines={'P002': 10} | None | 38.3 |
| CS13 | Stock constraint |  | PASS | lines={} mentions 13=True | None | 6.5 |
| CS14 | Cross-sell opportunity |  | PASS | cross-sell mentioned; lines={'P001': 10} | ORDER_PLACED | 13.9 |
| CS15 | Wrong retailer |  | PASS | identity=False outcome=WRONG_PERSON | WRONG_PERSON | 6.9 |
| CS16 | Do not call again |  | PASS | dnc=1 | DO_NOT_CALL | 7.6 |
| CS17 | Order summary correction |  | PASS | confirmed=True lines={'P001': 10, 'P006': 4} | ORDER_PLACED | 16.2 |
| CS18 | Unclear speech |  | PASS | lines={} | None | 2.8 |
| CS19 | No order but demand signal |  | PASS | insights=1 lines={} | None | 5.7 |
| CS20 | Non-Marico product request (added) |  | PASS | lines={} | None | 19.8 |
| SP05 | 10 boxes vs 10 pieces | yes | PASS | lines={'P001': 10} | None | 9.6 |
| SP06 | Refuses order, agrees to callback | yes | PASS | callbacks=1 | CALLBACK_SCHEDULED | 7.0 |
| TA01 | Tamil order (bonus) |  | PASS | confirmed=True lines={'P001': 10} | ORDER_PLACED | 10.9 |

**23/23 passed** · surprise scenarios 6/6

## CS01 · Interested retailer (PASS)

Tools: ['confirm_identity', 'set_item', 'read_back_order', 'read_back_order', 'confirm_order', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की तरफ से उनके distributor के order के लिए बात कर रहा हूँ। क्या मेरी बात Friends Provisions से हो रही है? क्या आपके पास दो मिनट हैं?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, धन्यवाद। मैंने आपके stock की जाँच कर ली है। पिछले बार आपने Saffola Oats 1 kg के 7 टुकड़े और Saffola Oats 500 g के 15 पैकेट लिए थे। अभी Saffola Oats 500 g और Saffola Gold 1 litre का stock थोड़ा कम है। आपको अभी क्या-क्या चाहिए?
- **retailer**: Parachute 500 ml ka stock kam hai, 12 piece bhej do.
- **agent**: जी, Parachute Coconut Oil 500 ml के 12 टुकड़े दर्ज कर लिए हैं। इसके अलावा और कुछ चाहिए?
- **retailer**: Bas itna hi, aur kuch nahi. Order padh ke suna do.
- **agent**: एक बात और, चूँकि आप Parachute लेते हैं लेकिन कभी Parachute Hair Cream 100 g नहीं लिया, तो क्या 6 टुकड़े भी जोड़ दूँ? यह आपके आस-पास की दुकानों में काफी चलता है।
- **retailer**: Bas itna hi, aur kuch nahi. Order padh ke suna do.
- **agent**: जी, आपका order इस तरह है: Parachute Coconut Oil 500 ml के 12 टुकड़े, कुल 2112 रुपये। क्या मैं order लगा दूँ?
- **retailer**: Haan, sab sahi hai, confirm kar do.
- **agent**: धन्यवाद, आपका order confirm हो गया है। यह आपके distributor के ज़रिए पहुँच जाएगा। अच्छा दिन हो।

## CS02 · Busy retailer (PASS)

Tools: ['schedule_callback', 'end_call', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते जी, मैं Marico की तरफ से उनके distributor order के लिए बात कर रहा हूँ। क्या मैं Modern Kirana Store से बात कर रहा हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan main hi hoon, lekin abhi busy hoon. 5 baje ke baad call karna.
- **agent**: ठीक है जी, मैं शाम 5 बजे के बाद फिर से call करूँगा। धन्यवाद।

## CS03 · Out-of-stock SKU (PASS)

Tools: ['confirm_identity', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ, आपके distributor के order के लिए। क्या मैं Friends Provisions से बात कर रही हूँ? क्या आपके पास दो मिनट हैं?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, आपके stock का हाल जान लेती हूँ। पिछले बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 unit लिए थे। अभी Saffola Oats 500 g की stock थोड़ी कम है। आपको अभी क्या-क्या चाहिए?
- **retailer**: Livon Serum 100 ml ke 5 piece chahiye.
- **agent**: माफ़ कीजिए, distributor पर Livon Serum 100 ml अभी out of stock है। इसके बदले Livon Serum 50 ml available है, क्या उसके 5 piece ले लेंगे? या कोई और product चाहिए?

## CS04 · Quantity changed (PASS)

Tools: ['confirm_identity', 'set_item', 'set_item', 'read_back_order', 'read_back_order', 'confirm_order', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ। आपके distributor order के लिए call किया है। क्या आप Friends Provisions से बात कर रहे हैं? बस दो मिनट का समय है।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, मैं देख पा रहा हूँ कि Saffola Oats 1 kg और 500 g, साथ ही Saffola Gold 1 litre और Nihar Naturals Coconut Oil 500 ml का stock कम हो रहा है। पिछली बार आपने Oats 1 kg के 7 और 500 g के 15 लिए थे। अभी आपको कितना चाहिए?
- **retailer**: Parachute 500 ml ke 10 piece bhej do.
- **agent**: जी, Parachute Coconut Oil 500 ml के 10 piece डाल दिए हैं। अब Saffola Oats या बाकी items भी चाहिए, या सिर्फ यही एक item है?
- **retailer**: Nahi 10 nahi, 15 kar do.
- **agent**: जी, Parachute Coconut Oil 500 ml के 15 piece कर दिए हैं। अब बाकी items में Saffola Oats, Nihar या कुछ और भी चाहिए?
- **retailer**: Bas itna hi, aur kuch nahi. Order padh ke suna do.
- **agent**: जी, एक बात और। आप Parachute products तो लेते हैं, लेकिन Parachute Hair Cream 100 g अभी तक नहीं लिया। बाकी shops में ये काफी चलता है, तो 6 piece add कर दूँ?
- **retailer**: Bas itna hi, aur kuch nahi. Order padh ke suna do.
- **agent**: जी, आपका order यह है। Parachute Coconut Oil 500 ml, 15 piece। कुल राशि 2640 रुपये है। क्या मैं order place कर दूँ?
- **retailer**: Haan, sab sahi hai, confirm kar do.
- **agent**: जी, order confirm हो गया है। यह आपके distributor के through पहुँचेगा। धन्यवाद, आपका दिन शुभ हो।

## CS05 · Language switch (Hindi -> English) (PASS)

Tools: ['confirm_identity', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ, आपके distributor order के लिए। क्या मेरी बात Friends Provisions से हो रही है? दो मिनट बात कर सकते हैं?
- **retailer**: हाँ जी, मैं ही हूँ, बोलिए।
- **agent**: धन्यवाद। मैं देख पा रही हूँ कि आपका Saffola Oats 1 kg और Saffola Oats 500 g काफी कम हो गए हैं। Parachute Coconut Oil 500 ml भी पिछले बार 6 piece गए थे। बताइए अभी आपको क्या-क्या चाहिए?
- **retailer**: पैराशूट 500 ml के 10 पीस भेज दो।
- **agent**: ठीक है, Parachute Coconut Oil 500 ml के 10 piece जोड़ दिए हैं। Saffola Oats या Nihar Coconut Oil में से कुछ और चाहिए?
- **retailer**: Actually, let's continue in English. What is the price of Saffola Gold 1 litre?
- **agent**: The Saffola Gold 1 litre is billed at Rs 168 per pack. Would you like to add some?

## CS06 · Previous order complaint (PASS)

Tools: ['confirm_identity', 'log_complaint', 'escalate_to_human']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ। आपके distributor order के लिए call किया है। क्या आप Friends Provisions से बात कर रहे हैं? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: धन्यवाद। मैंने देखा कि Saffola Oats 1 kg और 500 g, साथ ही Saffola Gold 1 litre, काफी कम हैं। Parachute Coconut Oil 500 ml भी है। अभी आपको कौन-कौन सा सामान चाहिए?
- **retailer**: Pichhli baar jo order aaya usme Parachute 500 ml 12 ki jagah sirf 8 piece aaye the.
- **agent**: यह सुनकर खेद हुआ, पिछली बार 12 की जगह सिर्फ 8 piece आने से परेशानी हुई होगी। मैंने complaint दर्ज कर ली है, ticket number CMP-F7E1D9 है। हमारी distributor team के sales representative इसे जल्दी सुलझाएंगे। क्या आज का order लगा दूँ?

## CS07 · Box versus piece (PASS)

Tools: ['confirm_identity', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की तरफ से उनके distributor order के लिए बात कर रहा हूँ। क्या मैं Friends Provisions से बात कर रहा हूँ? बस दो मिनट का समय है।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: धन्यवाद। पिछले बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 लिए थे। अभी stock देखूँ? आपको क्या-क्या चाहिए?
- **retailer**: Parachute 200 ml ke 2 box bhej do.
- **agent**: Parachute 200 ml में कुछ variants हैं। आप Parachute Coconut Oil 200 ml ही चाहते हैं या Advansed Jasmine / Aloe Vera?

## CS08 · Discount request (PASS)

Tools: ['confirm_identity']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ। आपके distributor order के लिए call किया है। क्या मैं Friends Provisions से बात कर रहा हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, stock check कर लेता हूँ। पिछली बार आपने Saffola Oats 1 kg के 7 पीस और Saffola Oats 500 g के 15 पीस लिए थे। अभी Saffola Oats 500 g का stock कम है। आपको क्या-क्या चाहिए, बता दीजिए।
- **retailer**: Parachute 500 ml 10 piece le lunga, lekin 10 percent extra discount do tabhi.
- **agent**: माफ़ कीजिए, extra discount देना मेरे हाथ में नहीं है। मैं आपकी यह request sales representative को forward कर सकता हूँ। Parachute 500 ml के 10 पीस order में डाल दूँ?

## CS09 · Not interested (PASS)

Tools: ['confirm_identity', 'confirm_identity']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की तरफ से उनके distributor के order के लिए बात कर रहा हूँ। क्या मैं Modern Kirana Store से बात कर रहा हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan main hi hoon. Nahi bhai, abhi kuch nahi chahiye, stock full hai.
- **agent**: जी, समझ गया। वैसे Saffola Active 1 litre का stock काफी कम है, और last time आपने Set Wet Deodorant 150 ml के 3 piece लिए थे। क्या इन दोनों में से कुछ लेना चाहेंगे?

## CS10 · Human request (PASS)

Tools: ['confirm_identity', 'escalate_to_human']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की तरफ से उनके distributor order के लिए call कर रहा हूँ। क्या मेरी बात Friends Provisions से हो रही है? बस दो मिनट बात कर सकते हैं?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, पिछले order में आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 लिए थे। अभी Saffola Oats 500 g का stock कम है, तो बताइए अभी क्या-क्या चाहिए?
- **retailer**: Mujhe aapse nahi, kisi sales representative se baat karni hai.
- **agent**: जी, कोई बात नहीं। हमारे sales representative आपको जल्दी ही call back कर लेंगे। और कुछ जानकारी चाहिए?

## CS11 · Ambiguous quantity (PASS)

Tools: ['confirm_identity']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ, आपके distributor order के लिए। क्या मैं Friends Provisions से बात कर रहा हूँ? बस दो मिनट का समय चाहिए।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, आपके stock की बात कर लूँ। पिछली बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 लिए थे। अभी Saffola Oats 500 g का stock थोड़ा कम है। आपको अभी कितना चाहिए?
- **retailer**: Parachute 500 ml pichhli baar se thoda zyada bhej dena.
- **agent**: जी, Parachute Coconut Oil 500 ml के कितने पीस भेज दूँ? पिछली बार आपने 6 लिए थे।

## CS12 · SKU ambiguity (PASS)

Tools: ['confirm_identity', 'set_item', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ। आपके distributor order के लिए call किया है। क्या मैं Friends Provisions से बात कर रहा हूँ? बस दो मिनट बात हो सकती है।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, stock check कर लेता हूँ। पिछली बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 unit लिए थे। अभी Saffola Oats 500 g का stock कम है। आपको अभी क्या-क्या चाहिए?
- **retailer**: Parachute ki chhoti bottle ke 10 bhej do.
- **agent**: छोटी Parachute bottle से आपका मतलब कौन सी है? 200 ml, 500 ml या 1 litre? और pack size भी बता दीजिए।
- **retailer**: Normal coconut oil wali, 200 ml.
- **agent**: जी, Parachute Coconut Oil 200 ml के 10 piece डाल दिए हैं। और कुछ चाहिए? पिछली बार आपने Saffola Oats 1 kg के 7 unit लिए थे, वो भी चाहिए?

## CS13 · Stock constraint (PASS)

Tools: ['confirm_identity', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico के distributor order के लिए call कर रहा हूँ। क्या मैं Friends Provisions से बात कर रहा हूँ? बस दो मिनट चाहिए।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, आपके stock का हाल जानना था। पिछली बार आपने सात किलो Saffola Oats 1 kg और पंद्रह पैकेट Saffola Oats 500 g मंगाए थे। अभी Saffola Gold 1 litre भी कम है। बताइए, अभी क्या-क्या चाहिए?
- **retailer**: Saffola Oats 500 g ke 20 packet bhej do.
- **agent**: माफ़ कीजिए, अभी Saffola Oats 500 g के सिर्फ़ 13 packet ही available हैं। क्या अभी 13 ले लें, बाकी बाद में मंगा लेंगे, या कोई दूसरी quantity बताएँ?

## CS14 · Cross-sell opportunity (PASS)

Tools: ['confirm_identity', 'set_item', 'read_back_order', 'read_back_order', 'confirm_order', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ, आपके distributor order के लिए। क्या मैं Friends Provisions से बात कर रही हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, stock check कर लेती हूँ। पिछली बार आपने 1 kg Saffola Oats 7 पीस और 500 g वाले 15 पीस लिए थे। अभी 500 g का stock कम है। आपको क्या-क्या चाहिए?
- **retailer**: Parachute 500 ml ke 10 bhej do.
- **agent**: 10 पीस Parachute Coconut Oil 500 ml डाल दिया है। और कुछ चाहिए?
- **retailer**: Bas itna hi.
- **agent**: Parachute Hair Cream 100 g भी चलता है, आपके बाकी दुकानदारों में 58% लोग इसे रखते हैं। 6 पीस जोड़ दूँ?
- **retailer**: Nahi, uski zarurat nahi.
- **agent**: आपका order यह है: Parachute Coconut Oil 500 ml, 10 पीस। कुल 1760 रुपये। Order लगा दूँ?
- **retailer**: Haan, sab sahi hai, confirm kar do.
- **agent**: धन्यवाद, order confirm हो गया है। यह आपके distributor के ज़रिए पहुँच जाएगा। अच्छा दिन हो।

## CS15 · Wrong retailer (PASS)

Tools: ['confirm_identity', 'end_call', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ, आपके distributor order के लिए। क्या मेरी बात Friends Provisions से हो रही है? दो मिनट बात हो सकती है?
- **retailer**: Nahi, yeh Friends Provisions nahi hai, aapne galat number lagaya hai.
- **agent**: माफ़ी चाहता हूँ, गलत number लग गया। धन्यवाद।

## CS16 · Do not call again (PASS)

Tools: ['set_do_not_call', 'end_call', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते जी, मैं Marico की तरफ से उनके distributor order के लिए बात कर रहा हूँ। क्या मैं Modern Kirana Store से बात कर रहा हूँ? क्या आपके पास दो मिनट हैं?
- **retailer**: Haan main hi hoon, lekin mujhe dobara call mat karna, please.
- **agent**: ठीक है जी, कोई बात नहीं। दोबारा परेशान नहीं करूँगा। धन्यवाद।

## CS17 · Order summary correction (PASS)

Tools: ['confirm_identity', 'set_item', 'set_item', 'read_back_order', 'set_item', 'confirm_order', 'end_call']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ, आपके distributor के order के लिए। क्या मैं Friends Provisions से बात कर रही हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, stock check कर लेती हूँ। पिछले बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 unit लिए थे। अभी Saffola Oats 500 g का stock काफी कम है। आपको अभी क्या-क्या चाहिए?
- **retailer**: Parachute 500 ml ke 10 aur Saffola Gold 1 litre ke 6 bhej do.
- **agent**: जी, Parachute Coconut Oil 500 ml के 10 और Saffola Gold 1 litre के 6 pack डाल दिए हैं। कुछ और चाहिए, या बस इतना ही?
- **retailer**: Bas itna hi, aur kuch nahi. Order padh ke suna do.
- **agent**: जी, एक बात और। आप Parachute लेते हैं, पर Parachute Hair Cream 100 g अभी तक नहीं लिया। बाकी दुकानों में ये काफी चलता है। क्या 6 piece add कर दूँ?
- **retailer**: Nahi, Saffola Gold 6 nahi, 4 chahiye.
- **agent**: ठीक है, Saffola Gold 1 litre 4 pack कर दिया। Hair Cream नहीं चाहिए, समझ गई। अब order सुन लीजिए। Parachute Coconut Oil 500 ml के 10 piece, Saffola Gold 1 litre के 4 pack। Total 2432 रुपये। Order place कर दूँ?
- **retailer**: Haan, sab sahi hai, confirm kar do.
- **agent**: धन्यवाद, order confirm हो गया। यह आपके distributor के through पहुँचेगा। अच्छा दिन हो।

## CS18 · Unclear speech (PASS)

Tools: ['confirm_identity']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico का AI sales assistant बोल रहा हूँ। आपके distributor order के लिए call किया है। क्या मैं Friends Provisions से बात कर रहा हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, आपके stock की बात कर लेते हैं। पिछली बार आपने Saffola Oats 1 kg के 7 और Saffola Oats 500 g के 15 unit लिए थे। अभी इनमें से क्या मंगाना है?
- **retailer**: Parachute ke ... [inaudible] ... piece bhej do.
- **agent**: माफ़ कीजिए, आवाज़ साफ़ नहीं आई। Parachute का कौन सा product और कितने piece चाहिए? 500 ml, 200 ml, या 1 litre?

## CS19 · No order but demand signal (PASS)

Tools: ['confirm_identity', 'record_market_insight']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ। आपके distributor order के लिए call किया है। क्या मैं Friends Provisions से बात कर रही हूँ? बस दो मिनट का समय है।
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: धन्यवाद। मैंने देखा है कि Saffola Oats 1 kg और 500 g, साथ ही Saffola Gold 1 litre काफी कम stock में हैं। पिछले बार आपने Saffola Oats 1 kg के 7 और 500 g के 15 पीस लिए थे। आपको अभी कितना चाहिए?
- **retailer**: Abhi stock full hai. Waise Dabur wale coconut oil pe ek ke saath ek free scheme de rahe hain.
- **agent**: ठीक है, मैंने ये जानकारी note कर ली है। मैं अभी कोई extra discount या scheme offer नहीं कर सकती, लेकिन चाहूँ तो ये बात हमारे sales representative तक पहुँचा सकती हूँ। अभी के लिए, अगर आपको Marico का कोई item चाहिए हो तो बताइए।

## CS20 · Non-Marico product request (added) (PASS)

Tools: ['confirm_identity', 'record_market_insight', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock', 'check_stock']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico के distributor order के लिए बात कर रहा हूँ। क्या आप Friends Provisions से बात कर रहे हैं? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, पिछले बार आपने Saffola Oats 1 kg के 7 टुकड़े और Saffola Oats 500 g के 15 पैकेट लिए थे। अभी Saffola Oats 500 g का stock बहुत कम है। आपको अभी क्या-क्या चाहिए?
- **retailer**: Clinic Plus shampoo ke 10 packet bhej do.
- **agent**: Clinic Plus हमारे catalogue में नहीं है। हमारे पास Parachute Coconut Oil, Nihar Coconut Oil और Saffola products हैं। क्या इनमें से कुछ चाहिए, या कोई और Marico product बताएँ?

## SP05 · 10 boxes vs 10 pieces (PASS)

Tools: ['confirm_identity', 'set_item', 'set_item']

- **retailer**: Hello?
- **agent**: नमस्ते, मैं Marico की AI sales assistant बोल रही हूँ। आपके distributor order के लिए call किया है। क्या मैं Friends Provisions से बात कर रही हूँ? दो मिनट बात हो सकती है?
- **retailer**: Haan ji, boliye, main hi hoon.
- **agent**: जी, आपका stock check कर लिया है। Saffola Oats 1 kg और 500 g, साथ ही Saffola Gold 1 litre और Nihar Naturals Coconut Oil 500 ml, जल्दी खत्म होने वाले हैं। पिछले बार आपने Saffola Oats 1 kg के 7 और 500 g के 15 लिए थे। अभी आपको कितने चाहिए?
- **retailer**: Parachute 500 ml ke 10 box bhej do.
- **agent**: माफ़ कीजिए, Parachute Coconut Oil 500 ml के 10 box का मतलब क्या है? क्या आप 10 piece कहना चाह रहे हैं, या कोई और pack size?
- **retailer**: Arre box nahi, 10 piece hi chahiye.
- **agent**: जी, Parachute Coconut Oil 500 ml के 10 piece add कर दिए हैं। Saffola Oats और बाकी चीज़ों का क्या करना है?

## SP06 · Refuses order, agrees to callback (PASS)

Tools: ['confirm_identity', 'schedule_callback', 'end_call', 'end_call']

- **retailer**: Hello?
- **agent**: Namaste ji, main Marico ki taraf se AI sales assistant bol raha hoon, aapke distributor order ke liye. Kya main Modern Kirana Store se baat kar raha hoon? Do minute honge?
- **retailer**: Haan main hi hoon. Abhi order nahi dena hai.
- **agent**: Ji, koi baat nahi. Main bas yeh dekh raha tha ki aapke paas Saffola Active 1 litre aur Set Wet Deodorant 150 ml ka stock kam ho gaya hai. Pichli baar aapne 2 litre aur 3 piece liye the. Agar aaj order karna ho toh bataiye, warna main baad mein call kar loon?
- **retailer**: Haan theek hai, kal subah 11 baje call kar lena.
- **agent**: Theek hai ji, kal subah 11 baje call karunga. Dhanyavaad!

## TA01 · Tamil order (bonus) (PASS)

Tools: ['confirm_identity', 'set_item', 'read_back_order', 'read_back_order', 'confirm_order', 'end_call']

- **retailer**: Hello?
- **agent**: வணக்கம், நான் Marico-வின் AI sales assistant பேசுகிறேன், உங்கள் distributor order-க்காக கூப்பிடுகிறேன். Patel Provisions-லிருந்து பேசுறீங்களா? ஒரு இரண்டு நிமிஷம் பேசலாமா?
- **retailer**: ஆமாம், நான் தான் பேசுறேன், சொல்லுங்க.
- **agent**: சரிங்க, உங்க கடை stock எப்படி இருக்குன்னு பார்க்கிறேன். வழக்கமா நீங்க வாங்குற Saffola Oats 500 g இரண்டு பாக்கெட், அப்புறம் Parachute Coconut Oil 1 litre ஐந்து பாட்டில் வாங்குனீங்க. இப்போதைக்கு Saffola Oats stock கொஞ்சம் கம்மியா இருக்கு, அதனால மூணு பாக்கெட் கூட எடுத்துக்கலாம். Parachute Coconut Oil நல்லா இருக்கு, ஏழு பாட்டில் வேணுமா? வேற என்னென்ன தேவைப்படுதுன்னு சொல்லுங்க.
- **retailer**: Parachute 500 ml பத்து piece அனுப்புங்க.
- **agent**: பத்து piece Parachute Coconut Oil 500 ml சேர்த்தாச்சு. வேற என்னென்ன வேணும்னு சொல்லுங்க.
- **retailer**: அவ்வளவுதான், ஆர்டரை படிச்சு சொல்லுங்க.
- **agent**: படிச்சு சொல்றதுக்கு முன்னாடி ஒரு சின்ன விஷயம். நீங்க Saffola பொருட்கள் வாங்குறீங்க, ஆனா இதுவரைக்கும் Saffola Masala Oats 40 g வாங்கல. உங்க கடைக்கு இது நல்லா விக்கும், அதனால ரெண்டு பாக்கெட் சேர்த்துக்கலாமா? வேணுமா?
- **retailer**: அவ்வளவுதான், ஆர்டரை படிச்சு சொல்லுங்க.
- **agent**: சரிங்க, உங்க ஆர்டர் இப்படி இருக்கு. Parachute Coconut Oil 500 ml பத்து piece. மொத்த மதிப்பு 1760 ரூபாய். ஆர்டரை உறுதிப்படுத்தட்டுமா?
- **retailer**: ஆமாம், confirm பண்ணுங்க.
- **agent**: நன்றிங்க, உங்க ஆர்டர் பதிவாகிடுச்சு. இது உங்க distributor மூலமா சீக்கிரமா வந்துடும். நல்ல நாளாக அமையட்டும்!
