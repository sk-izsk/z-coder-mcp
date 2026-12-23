"""Versioned standard Claude API-equivalent estimates, never subscription charges.

Rates verified 2026-12-22 at the linked provider documentation. Unsupported model,
unknown counters and unknown cache TTL produce unknown or bounded estimates.
No paid reset prices, subscription deductions, speed or regional surcharges are inferred.
"""
from companion.usage import _number

SOURCE='https://platform.claude.com/docs/en/about-claude/pricing'
VERIFIED='2026-12-22'
# USD per million: uncached input, output, 5-minute write, 1-hour write, cache hit.
RATES={
    'claude-fable-5-2':(8,40,10,16,.2),
    'claude-fable-5-1':(10,50,12.5,20,.25),
    'claude-fable-5':(10,50,12.5,20,1),
    'claude-opus-5-6':(4,20,5,8,.2),
    'claude-opus-5-5':(4,20,5,8,.2),
    **{'claude-opus-'+version:(5,25,6.25,10,.5) for version in ('5','4-8','4-7','4-6')},
    'claude-sonnet-5-6':(2,10,2.5,4,.1),
    'claude-sonnet-5-5':(2,10,2.5,4,.1),
    'claude-sonnet-5':(2,10,2.5,4,.2),
    'claude-sonnet-4-6':(3,15,3.75,6,.3),
    'claude-haiku-5-5':(.1,.5,.125,.2,.01),
    'claude-haiku-4-5-20251001':(1,5,1.25,2,.1),
}
CONTEXT_WINDOWS={model:1_000_000 for model in RATES if model!='claude-haiku-4-5-20251001'}


def claude_cost(records):
    lower=upper=0;known=0
    for record in records:
        model=record.get('model');usage=record.get('usage') or {};rates=RATES.get(model)
        if not rates:continue
        values=[_number(usage.get(k)) for k in ('input_tokens','output_tokens','cache_read_input_tokens','cache_creation_input_tokens')]
        if any(v is None for v in values):continue
        input_tokens,output,hit,write=values
        if model=='claude-haiku-5-5' and input_tokens+hit+write>100000:rates=(.5,2.5,.625,1,.05)
        base=input_tokens*rates[0]+output*rates[1]+hit*rates[4]
        cache=usage.get('cache_creation') or {}
        five=_number(cache.get('ephemeral_5m_input_tokens'));hour=_number(cache.get('ephemeral_1h_input_tokens'))
        if five is not None and hour is not None and five+hour==write:
            low=high=base+five*rates[2]+hour*rates[3]
        else:low,high=base+write*rates[2],base+write*rates[3]
        lower+=low/1e6;upper+=high/1e6;known+=1
    return {'amount':lower if known and lower==upper else None,'minimum':lower if known else None,'maximum':upper if known else None,
            'currency':'USD','measurement':'estimated' if known==len(records) and known else 'partial_estimate' if known else 'unavailable',
            'label':'Estimated standard API-equivalent cost','pricedRequests':known,'totalRequests':len(records),
            'pricingVerifiedAt':VERIFIED,'pricingSource':SOURCE,
            'coverage':'Available deduplicated requests only. Cache TTL uncertainty is a range. Excludes tools, regional/speed premiums and subscription billing.'}
