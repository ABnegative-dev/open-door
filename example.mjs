// The claim this page starts from. Everything in it is invented: the person, the
// merchant, the bank, the forum and the agent. The keys are the published Ed25519
// test vectors from RFC 8032, section 7.1, so the page can sign in front of you;
// they are public knowledge and protect nothing.

export const KEYS = {
  person: { // RFC 8032 TEST 1
    seed: '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60',
    public: 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a',
  },
  operator: { // RFC 8032 TEST 2
    seed: '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb',
    public: '3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c',
  },
  stranger: { // RFC 8032 TEST 3
    seed: 'c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7',
    public: 'fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025',
  },
};

export const PAPERS = {
  'bank-statement': {
    title: 'Bank statement, November 2026',
    label: 'bank statement',
    pages: [
      [
        'NAVAPURA CO-OPERATIVE BANK',
        'STATEMENT OF ACCOUNT',
        '',
        'Account holder: MEERA RAO',
        'Period: 01.11.2026 to 30.11.2026',
        '',
        'Date        Description                            Debit    Balance',
        '01.11.2026  Opening balance                               19,739.50',
        '03.11.2026  UPI/TARANG MEDIA/SUBSCRIPTION/7731  1,499.00  18,240.50',
        '03.11.2026  UPI/TARANG MEDIA/SUBSCRIPTION/7732  1,499.00  16,741.50',
        '09.11.2026  UPI/NAVAPURA WATER BOARD              412.00  16,329.50',
        '',
      ].join('\n'),
    ],
  },
  'order-email': {
    title: 'Order confirmation from Tarang Media, 03.11.2026',
    label: 'order confirmation',
    pages: [
      [
        'From: Tarang Media <orders@tarang.example>',
        'To: Meera Rao',
        'Date: 03.11.2026',
        'Subject: Your order TM-48213',
        '',
        'Thank you for subscribing. This confirms one annual subscription',
        'at Rs. 1,499, billed on 03.11.2026.',
        '',
        'Order number: TM-48213',
        '',
      ].join('\n'),
    ],
  },
  'refund-request': {
    title: 'Refund request and reply, 05.11.2026',
    label: 'refund request',
    pages: [
      [
        'From: Meera Rao',
        'To: Tarang Media <help@tarang.example>',
        'Date: 05.11.2026',
        'Subject: Charged twice for order TM-48213',
        '',
        'I was charged Rs. 1,499 twice on 03.11.2026 for one subscription.',
        'Please refund the second charge.',
        '',
      ].join('\n'),
      [
        'From: Tarang Media <help@tarang.example>',
        'To: Meera Rao',
        'Date: 05.11.2026',
        'Subject: Re: Charged twice for order TM-48213',
        '',
        'Your request is under review. We will write to you within 30 days.',
        '',
      ].join('\n'),
    ],
  },
};
