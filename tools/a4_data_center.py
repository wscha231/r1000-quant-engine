"""One bounded research index over existing originals; no new collector or authority."""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import timedelta
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import a4_primary_sources as p,a4_primary_macro_sources as e,a4_financing_sources as f
from tools import market_analysis_engine as market,collect_a4_primary_data as collector
from tools import a4_macro_learning as learning,run_a4_research_cycle as cycle
from tools import a4_rtdsm_sources as vintage, a4_rtdsm_extension as extension
from tools import a4_flow_relationships as flow, a4_flow_price_inputs as flow_prices
from tools import a4_index_direction as index_direction
from tools.macro_history_sources import digest,encoded,exclusive
from tools.macro_research_checkpoint import LocalTransport,RcloneTransport

SCHEMA='a4-data-center-catalog-v1'
MAX_CAPTURES=8
MAX_ROWS=150000
MAX_BYTES=64*1024**2
FEEDS=collector.FEED_ORDER+e.FEEDS+f.FEEDS
ADAPTERS={adapter.SCHEMA:adapter for adapter in (p,e,f)}
SAFETY=dict(source_admitted=False,historical_pit_certified=False,training_admitted=False,
    automatic_promotion_allowed=False,accepted_model_changed=False,accepted_portfolio_changed=False,
    ledger_mutated=False,orders_generated=False)
LOADED_INDEX_SHA256=digest(Path(__file__).read_bytes())
LOADED_COLLECTOR_SHA256=digest(Path(collector.__file__).read_bytes().replace(b'\r\n',b'\n'))
LOADED_INDEX_DIRECTION_SHA256=digest(Path(index_direction.__file__).read_bytes())


def index_identity():
    identity=market.implementation_identity()
    identity[Path(__file__).name]=digest(Path(__file__).read_bytes())
    identity[Path(flow.__file__).name]=digest(Path(flow.__file__).read_bytes())
    identity[Path(flow_prices.__file__).name]=digest(Path(flow_prices.__file__).read_bytes())
    identity[Path(index_direction.__file__).name]=digest(Path(index_direction.__file__).read_bytes())
    identity[Path(vintage.__file__).name]=digest(Path(vintage.__file__).read_bytes())
    identity[Path(extension.__file__).name]=digest(Path(extension.__file__).read_bytes())
    identity[Path(collector.__file__).name]=digest(Path(collector.__file__).read_bytes().replace(b'\r\n',b'\n'))
    path=Path(__file__).resolve().parents[1]/'docs/research_data_access.json'
    identity[path.name]=digest(path.read_bytes())
    return identity


def pin(value):
    p.check(type(value) is str and re.fullmatch('[a-f0-9]{64}',value),'DATA_CENTER_PIN')
    return value


class OriginalReader:
    """Cache exact objects within one invocation, never bypass the paired Reader."""
    def __init__(self,transport,*,local=False,budget=None):
        self.transport=transport;self.local=local;self.cache={};self.budget=budget if budget is not None else {'bytes':0}
    def read(self,path):
        p.check(path.startswith(p.PREFIX+'/'),'DATA_CENTER_ORIGINAL_SCOPE')
        suffix=path[len(p.PREFIX)+1:]
        p.check(re.fullmatch(r'(objects/[a-f0-9]{64}|generations/[a-f0-9]{64}\.json|executions/[a-f0-9]{64}\.json)',suffix),
            'DATA_CENTER_ORIGINAL_SCOPE')
        if path not in self.cache:
            raw=self.transport.read(suffix if self.local else path)
            p.check(type(raw) is bytes and 0<len(raw)<=p.MAX_ORIGINAL,'DATA_CENTER_OBJECT_BUDGET')
            self.budget['bytes']+=len(raw);p.check(self.budget['bytes']<=MAX_BYTES,'DATA_CENTER_READ_BUDGET')
            self.cache[path]=raw
        return self.cache[path]
    def write(self,*args):raise ValueError('DATA_CENTER_ORIGINAL_READ_ONLY')


def vintage_context(references,cutoff,*,remote=None,budget=None):
    """Explicit dated-vintage pins, separate from revised-current risk operands."""
    p.check(type(references) is list and len(references)<=MAX_CAPTURES,'DATA_CENTER_VINTAGE_BUDGET')
    selected={};seen=set();audit=[];result=[];used=0
    for ref in references:
        p.check(type(ref) is dict and set(ref)=={'root','generation_sha256'},'DATA_CENTER_VINTAGE_REFERENCE')
        sha=pin(ref['generation_sha256']);p.check(sha not in seen,'DATA_CENTER_DUPLICATE_VINTAGE');seen.add(sha)
        if ref['root'] is None:
            p.check(remote is not None,'DATA_CENTER_VINTAGE_TRANSPORT');reader=remote
        else:
            path=Path(ref['root']);p.check(path.is_dir() and not any(q.is_symlink() for q in (path,*path.parents)),
                'DATA_CENTER_SOURCE_SYMLINK')
            reader=OriginalReader(LocalTransport(path),local=True,budget=budget)
        raw=p.read_object(reader,p.PREFIX+'/generations/'+sha+'.json',sha,65536);meta=p.f.strict_json(raw)
        p.check(meta.get('schema')==vintage.SCHEMA and meta.get('feed') in vintage.FEEDS,'DATA_CENTER_VINTAGE_SCHEMA')
        if p.clock(meta['collected_at'])>p.clock(cutoff):
            audit.append(dict(generation_sha256=sha,status='EXCLUDED_FUTURE_VINTAGE_CAPTURE'));continue
        feed=meta['feed'];old=selected.get(feed)
        p.check(old is None or p.clock(old[2]['collected_at'])!=p.clock(meta['collected_at']),
            'DATA_CENTER_AMBIGUOUS_VINTAGE_CAPTURE')
        if old is None or p.clock(old[2]['collected_at'])<p.clock(meta['collected_at']):selected[feed]=(reader,sha,meta)
    for feed,(reader,sha,_) in sorted(selected.items()):
        rows,meta=vintage.read_generation(reader,sha,cutoff=cutoff);used+=len(rows)
        p.check(used<=MAX_ROWS,'DATA_CENTER_ROW_BUDGET')
        visible=vintage.asof_rows(rows,cutoff);latest=max(visible,key=lambda r:r['observation_date'])
        result.append(dict(feed=feed,generation_sha256=sha,status='VERIFIED_DATED_VINTAGE_RESEARCH_ONLY',
            original_sha256=meta['original_sha256'],normalized_object_sha256=meta['normalized_object_sha256'],
            documentation_sha256=meta['documentation_sha256'],rights_notice_sha256=meta['rights_notice_sha256'],
            normalizer_sha256=meta['normalizer_sha256'],source_uri=meta['source_uri'],
            collected_at=meta['collected_at'],observations=len(rows),vintages=meta['vintages'],
            first_vintage_month=meta['first_vintage_month'],last_vintage_month=meta['last_vintage_month'],
            retained_months_per_vintage=meta['retained_months_per_vintage'],latest=latest,
            historical_use=meta['historical_use'],publication_time_verified=False,
            original_pairs_remote_verified=reader is remote and remote is not None
                and remote.transport.remote_verified is True,**SAFETY))
    return result,audit,used


def extension_vintage_context(references,cutoff,*,remote=None,budget=None):
    """Explicit dated-vintage pins, separate from revised-current risk operands."""
    p.check(digest(Path(collector.__file__).read_bytes().replace(b'\r\n',b'\n'))==LOADED_COLLECTOR_SHA256,
        'DATA_CENTER_LOADED_COLLECTOR_CHANGED')
    p.check(type(references) is list and len(references)<=MAX_CAPTURES,'DATA_CENTER_EXTENSION_BUDGET')
    selected={};seen=set();audit=[];result=[];used=0
    for ref in references:
        p.check(type(ref) is dict and set(ref)=={'root','generation_sha256','execution_sha256'},'DATA_CENTER_VINTAGE_REFERENCE')
        sha=pin(ref['generation_sha256']);p.check(sha not in seen,'DATA_CENTER_DUPLICATE_VINTAGE');seen.add(sha)
        if ref['root'] is None:
            p.check(remote is not None,'DATA_CENTER_VINTAGE_TRANSPORT');reader=remote
        else:
            path=Path(ref['root']);p.check(path.is_dir() and not any(q.is_symlink() for q in (path,*path.parents)),
                'DATA_CENTER_SOURCE_SYMLINK')
            reader=OriginalReader(LocalTransport(path),local=True,budget=budget)
        raw=p.read_object(reader,p.PREFIX+'/generations/'+sha+'.json',sha,65536);meta=p.f.strict_json(raw)
        p.check(meta.get('schema')==extension.SCHEMA and meta.get('feed') in extension.FEEDS,'DATA_CENTER_VINTAGE_SCHEMA')
        if p.clock(meta['collected_at'])>p.clock(cutoff):
            audit.append(dict(generation_sha256=sha,status='EXCLUDED_FUTURE_VINTAGE_CAPTURE'));continue
        execution_pin=pin(ref['execution_sha256'])
        execution_raw=p.read_object(reader,p.PREFIX+'/executions/'+execution_pin+'.json',execution_pin,128*1024)
        execution=p.f.strict_json(execution_raw)
        p.check(type(execution) is dict and execution.get('schema')=='a4-rtdsm-extension-execution-v1' and
            execution.get('status') in {'LOCAL_EXTENSION_RESEARCH_CAPTURE_COMPLETE','DURABLE_EXTENSION_RESEARCH_CAPTURE_COMPLETE','LOCAL_EXTENSION_TRANSPORT_CHECKED'} and
            execution.get('requested_feeds')==list(extension.FEEDS) and execution.get('failures')==[] and
            execution.get('not_run_feeds')==[] and len(execution.get('generation_sha256s',[]))==3 and
            sha in execution['generation_sha256s'] and all(execution.get(k) is False for k in (*SAFETY,*extension.SAFETY,'model_fit_performed','a3_executed','a5_executed')),
            'DATA_CENTER_EXTENSION_EXECUTION_BINDING')
        p.check(p.clock(meta['collected_at'])<=p.clock(execution['cutoff'])<=p.clock(execution['completed_at'])<=p.clock(cutoff),
            'DATA_CENTER_EXTENSION_EXECUTION_CLOCK')
        p.check(re.fullmatch('[a-f0-9]{40}',execution.get('code_sha','')) and pin(execution.get('recipe_sha256')),
            'DATA_CENTER_EXTENSION_EXECUTION_CODE')
        generations=execution['generation_sha256s'];captures=execution.get('captures');publication=execution.get('publication')
        p.check(all(type(x) is str and re.fullmatch('[a-f0-9]{64}',x) for x in generations) and
            len(set(generations))==3 and type(captures) is list and len(captures)==3 and
            all(type(x) is dict and set(x)=={'feed','generation_sha256','reused'} and type(x['reused']) is bool for x in captures) and
            [x['feed'] for x in captures]==list(extension.FEEDS) and
            [x['generation_sha256'] for x in captures]==generations and
            next(x['feed'] for x in captures if x['generation_sha256']==sha)==meta['feed'],
            'DATA_CENTER_EXTENSION_CAPTURE_BINDING')
        recipe_raw=p.read_object(reader,p.PREFIX+'/objects/'+execution['recipe_sha256'],execution['recipe_sha256'],65536)
        recipe=p.f.strict_json(recipe_raw)
        recipe_keys={'schema','feeds','start','through','rights_notice_sha256','normalizer_sha256',
            'legacy_codec_sha256','shared_codec_sha256','collector_sha256','reuse_generations'}
        p.check(type(recipe) is dict and set(recipe)==recipe_keys and recipe['schema']=='a4-rtdsm-extension-capture-recipe-v1' and
            recipe['feeds']==list(extension.FEEDS) and
            all(recipe[k]==meta[j] for k,j in (('start','requested_start'),('through','requested_through'),
                ('rights_notice_sha256','rights_notice_sha256'),('normalizer_sha256','normalizer_sha256'),
                ('legacy_codec_sha256','legacy_codec_sha256'),('shared_codec_sha256','shared_codec_sha256'))) and
            recipe['collector_sha256']==LOADED_COLLECTOR_SHA256 and
            type(recipe['reuse_generations']) is dict and set(recipe['reuse_generations'])<=set(extension.FEEDS) and
            all(type(x) is str and re.fullmatch('[a-f0-9]{64}',x) for x in recipe['reuse_generations'].values()) and
            all(x['reused']==(x['feed'] in recipe['reuse_generations']) and
                (not x['reused'] or recipe['reuse_generations'][x['feed']]==x['generation_sha256']) for x in captures),
            'DATA_CENTER_EXTENSION_RECIPE_BINDING')
        if execution['status']=='LOCAL_EXTENSION_RESEARCH_CAPTURE_COMPLETE':
            p.check(publication==[],'DATA_CENTER_EXTENSION_PUBLICATION_BINDING')
        else:
            remote_success=execution['status']=='DURABLE_EXTENSION_RESEARCH_CAPTURE_COMPLETE'
            fields={'generation_sha256','observations','transport_readback_verified',*extension.SAFETY}
            p.check(type(publication) is list and len(publication)==3 and
                all(type(x) is dict and set(x)==fields and type(x['observations']) is int and x['observations']>0 and
                    x['transport_readback_verified'] is remote_success and all(x[k] is False for k in extension.SAFETY) for x in publication) and
                [x['generation_sha256'] for x in publication]==generations and
                next(x['observations'] for x in publication if x['generation_sha256']==sha)==meta['observations'],
                'DATA_CENTER_EXTENSION_PUBLICATION_BINDING')

        if ref['root'] is not None:
            p.check(not (Path(ref['root']).parent/'publication_failed.json').exists(),'DATA_CENTER_EXTENSION_PUBLICATION_FAILED')
        feed=meta['feed'];old=selected.get(feed)
        p.check(old is None or p.clock(old[2]['collected_at'])!=p.clock(meta['collected_at']),
            'DATA_CENTER_AMBIGUOUS_VINTAGE_CAPTURE')
        if old is None or p.clock(old[2]['collected_at'])<p.clock(meta['collected_at']):selected[feed]=(reader,sha,meta,execution_pin)
    for feed,(reader,sha,_,execution_pin) in sorted(selected.items()):
        rows,meta=extension.read_generation(reader,sha,cutoff=cutoff);used+=len(rows)
        p.check(meta['capture_ref'] is not None and meta['capture_clock_precision']=='BODY_COMPLETION_CALLER_REFERENCE',
            'DATA_CENTER_EXTENSION_CAPTURE_CLOCK_REQUIRED')
        p.check(used<=MAX_ROWS,'DATA_CENTER_ROW_BUDGET')
        visible=extension.asof_rows(rows,cutoff);latest=max(visible,key=lambda r:r['observation_date'])
        result.append(dict(feed=feed,generation_sha256=sha,execution_sha256=execution_pin,collection_execution_verified=True,status='VERIFIED_EXTENSION_DATED_VINTAGE_RESEARCH_ONLY',
            original_sha256=meta['original_sha256'],normalized_object_sha256=meta['normalized_object_sha256'],
            documentation_sha256=meta['documentation_sha256'],rights_notice_sha256=meta['rights_notice_sha256'],
            normalizer_sha256=meta['normalizer_sha256'],source_uri=meta['source_uri'],
            collected_at=meta['collected_at'],observations=len(rows),vintages=meta['vintages'],
            first_vintage_month=meta['first_vintage_month'],last_vintage_month=meta['last_vintage_month'],
            retained_months_per_vintage=meta['retained_months_per_vintage'],latest=latest,
            historical_use=meta['historical_use'],publication_time_verified=False,
            original_pairs_remote_verified=reader is remote and remote is not None
                and remote.transport.remote_verified is True,**SAFETY))
    return result,audit,used



def summarise(rows,feed,cutoff):
    groups=defaultdict(list)
    for row in rows:
        key=row.get('logical_id')
        if key is None:
            key=(row['sector']+':'+row['measure'] if row['kind']=='SLOOS' else
                'term_'+str(row['original_term_years']) if row['kind']=='TREASURY_AUCTION' else feed)
        groups[key].append(row)
    result=[]
    fields=('value','unit','frequency','measurement_basis','seasonal_basis','bank_aggregation',
        'observation_date','available_at','collected_at','published_at','source_id','source_uri',
        'kind','bid_to_cover','reopening','original_term_years','measure','sector','respondents',
        'term_premium_10y_percent','fitted_yield_10y_percent','expected_short_rate_10y_percent')
    for key,series in sorted(groups.items()):
        latest=max(series,key=lambda r:r['observation_date'])
        age=(p.clock(cutoff).date()-p.day(latest['observation_date'])).days
        max_age=latest.get('max_age_days',45 if feed.startswith('auction_') else
            150 if feed.startswith('sloos_') else 7 if feed=='acm_daily' else 62)
        missing=('value' in latest and latest['value'] is None) or latest.get('native_value_status')=='MISSING'
        result.append(dict(series=key,observations=len(series),first_observation=min(r['observation_date'] for r in series),
            last_observation=latest['observation_date'],native_frequency=latest.get('frequency',
                'auction_event' if feed.startswith('auction_') else 'release_event'),
            status='MISSING_LATEST' if missing else 'STALE' if age>max_age else 'OBSERVED',
            missing_values=sum('value' in r and r['value'] is None for r in series),
            latest={k:latest[k] for k in fields if k in latest},historical_use='FORWARD_CAPTURE_ONLY'))
    return result


def describe_weekly_history(rows,feed,cutoff):
    """Fixed balance-change descriptions; never a historical decision or trained feature."""
    pairs={'h41':(('tga_week_average','reserves_week_average'),),
        'h8':(('deposits_all','loans_all'),('deposits_all','cash_assets_all'))}.get(feed,())
    needed={key for pair in pairs for key in pair};panel={}
    for row in rows:
        if row.get('logical_id') not in needed or row['value'] is None:continue
        if p.clock(row['available_at'])>p.clock(cutoff) or p.day(row['observation_date'])>p.clock(cutoff).date():continue
        p.check(row['frequency']=='weekly','DATA_CENTER_DESCRIPTION_FREQUENCY')
        key=(row['logical_id'],row['observation_date']);p.check(key not in panel,'DATA_CENTER_DUPLICATE_VINTAGE')
        panel[key]=row
    result=[]
    for left,right in pairs:
        changes=[]
        dates=sorted(date for key,date in panel if key==left)
        for date in dates:
            previous=(p.day(date)-timedelta(days=7)).isoformat()
            keys=((left,date),(left,previous),(right,date),(right,previous))
            if not all(key in panel for key in keys):continue
            observed=[panel[key] for key in keys]
            p.check(len({(r['unit'],r['measurement_basis'],r['seasonal_basis'],r.get('bank_aggregation')) for r in observed})==1,
                'DATA_CENTER_DESCRIPTION_SEMANTICS')
            x=observed[0]['value']-observed[1]['value'];y=observed[2]['value']-observed[3]['value']
            p.check(math.isfinite(x) and math.isfinite(y),'DATA_CENTER_DESCRIPTION_NUMERIC_SCALE')
            changes.append((date,x,y))
        correlation=None
        if len(changes)>=3:
            xs=[r[1] for r in changes];ys=[r[2] for r in changes]
            sx=max(map(abs,xs));sy=max(map(abs,ys))
            if sx and sy:
                xs=[x/sx for x in xs];ys=[y/sy for y in ys]
                mx=math.fsum(xs)/len(xs);my=math.fsum(ys)/len(ys)
                xx=math.fsum((x-mx)**2 for x in xs);yy=math.fsum((y-my)**2 for y in ys)
                if xx and yy:correlation=max(-1.,min(1.,math.fsum((x-mx)*(y-my) for x,y in zip(xs,ys))/math.sqrt(xx*yy)))
        result.append(dict(left=left,right=right,frequency='weekly',transformation='EXACT_7_DAY_BALANCE_DIFFERENCE',
            paired_changes=len(changes),first_change=changes[0][0] if changes else None,last_change=changes[-1][0] if changes else None,
            pearson_correlation=correlation,status='DESCRIPTIVE_ONLY' if correlation is not None else 'INSUFFICIENT_EVIDENCE',
            vintage='CURRENT_REVISED_DESCRIPTION',historical_decision_tested=False,causal_effect_identified=False,
            predictive_evidence=False,structural_adjustments_reconstructed=False,stock_or_mmf_transfer_identified=False))
    return result


def learning_readiness(root,policy_sha,cutoff):
    result=dict(status='BLOCKED',blockers=['REVIEWED_LEARNING_REQUEST_POLICY_AND_ORIGINALS_REQUIRED'],
        target_prices={},missing_targets=list(learning.analysis.TARGETS),model_fit_performed=False,
        benchmark_research_status='BLOCKED',benchmark_targets=['SPY','QQQ'],missing_benchmark_targets=['SPY','QQQ'],
        execution_route='tools/run_a4_research_cycle.py; existing restored-state and monthly challenger gates',
        financing_recipe='INDEPENDENT_FEATURE_RECIPE_REVIEW_REQUIRED')
    if root is None or policy_sha is None:return result
    try:
        payload,policy,resolve=cycle.load_learning(Path(root),policy_sha)
        p.check(type(payload) is dict and type(policy) is dict,'DATA_CENTER_LEARNING_SCHEMA')
        p.check(p.clock(payload['cutoff'])<=p.clock(cutoff),'DATA_CENTER_FUTURE_LEARNING_INPUT')
        p.check(p.clock(policy['available_at'])<=p.clock(cutoff)<p.clock(policy['expires_at']),
            'DATA_CENTER_LEARNING_POLICY_NOT_CURRENT')
        learning.validate_inputs(payload,policy,digest(encoded(policy)),resolve)
        prices={}
        for target,records in sorted(payload['prices'].items()):
            p.check(records,'DATA_CENTER_EMPTY_PRICE_TARGET')
            series=learning.price_series(records,payload['sessions'],payload['cutoff'])
            prices[target]=dict(observations=len(records),valid_prices=int(series.notna().sum()),first_session=min((r['session'] for r in records),default=None),
                last_session=max((r['session'] for r in records),default=None))
        p.check(prices and payload['observations'],'DATA_CENTER_EMPTY_LEARNING_INPUTS')
        usable={target for target,item in prices.items() if item['valid_prices']>0}
        missing=sorted(set(learning.analysis.TARGETS)-usable)
        missing_benchmarks=sorted({'SPY','QQQ'}-usable)
        result.update(status='PARTIAL_VALIDATED_INPUTS' if missing else 'VALIDATED_RESEARCH_INPUTS_NOT_EXECUTED',
            blockers=['DECLARED_TARGET_COVERAGE_INCOMPLETE'] if missing else [],target_prices=prices,
            missing_targets=missing,missing_benchmark_targets=missing_benchmarks,
            benchmark_research_status='BLOCKED' if missing_benchmarks else 'VALIDATED_BENCHMARK_INPUTS_NOT_EXECUTED',
            input_sha256=digest(encoded(payload)),external_policy_sha256=policy_sha,
            input_cutoff=payload['cutoff'])
    except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
        result['blockers']=['LEARNING_POLICY_ORIGINALS_CLOCK_OR_PRICE_BASIS_NOT_VERIFIED']
    return result


def lake_metadata(transport,cutoff):
    """Discover as-of legacy metadata only; never restore packs or claim admission."""
    result=dict(status='NOT_PROBED',execution_verified=False,original_packs_verified=False,
        source_admitted=False,training_admitted=False,reader='tools/long_history_lake.py:Lake.verified_execution')
    if transport is None:return result
    try:
        from tools.long_history_lake import PREFIX,SCHEMA as lake_schema
        used=0;sizes={};asof=p.clock(cutoff)
        def read(folder,sha,limit):
            nonlocal used
            pin(sha);raw=transport.read(PREFIX+'/'+folder+'/'+sha)
            p.check(type(raw) is bytes and 0<len(raw)<=limit and digest(raw)==sha,'DATA_CENTER_LAKE_OBJECT')
            used+=len(raw);p.check(used<=8*1024**2,'DATA_CENTER_LAKE_BUDGET')
            sizes[(folder,sha)]=len(raw)
            value=p.f.strict_json(raw);p.check(type(value) is dict,'DATA_CENTER_LAKE_SCHEMA');return value
        names=transport.names(PREFIX+'/commits')
        p.check(type(names) is list and len(names)==len(set(names)) and len(names)<=256,'DATA_CENTER_LAKE_INVENTORY')
        entries={pin(name):read('commits',name,128*1024) for name in names}
        parent=None;generation=0;chosen=None;visible_commits=[];future_seen=False
        while entries:
            following=[(sha,row) for sha,row in entries.items() if row.get('parent')==parent]
            p.check(len(following)==1,'DATA_CENTER_LAKE_FORK')
            parent,last=following[0];generation+=1
            p.check(last.get('schema')=='long-history-commit-v1' and type(last.get('generation')) is int and last['generation']==generation,
                'DATA_CENTER_LAKE_CHAIN')
            if p.clock(last['created_at'])<=asof:
                p.check(not future_seen,'DATA_CENTER_LAKE_CLOCK_ORDER')
                chosen=(parent,last,generation);visible_commits.append(parent)
            else:future_seen=True
            del entries[parent]
        p.check(chosen is not None,'DATA_CENTER_LAKE_CLOCK')
        parent,last,generation=chosen
        catalog=read('catalogs',last['catalog'],4*1024**2)
        p.check(catalog.get('schema')==lake_schema and catalog.get('generation')==generation
            and catalog.get('eligible_for_selector') is False and type(catalog.get('datasets')) is dict
            and len(catalog['datasets'])<=4096,'DATA_CENTER_LAKE_CATALOG')
        p.check(all(type(k) is str and re.fullmatch('[A-Za-z0-9_./:-]{1,128}',k) and type(v) is dict
            and type(v.get('status')) is str and re.fullmatch('[A-Z_]{1,40}',v['status'])
            for k,v in catalog['datasets'].items()),'DATA_CENTER_LAKE_DATASET_SCHEMA')
        executions=transport.names(PREFIX+'/executions')
        p.check(type(executions) is list and len(executions)==len(set(executions)) and len(executions)<=256,
            'DATA_CENTER_LAKE_EXECUTIONS')
        matches=[]
        for sha in executions:
            item=read('executions',sha,256*1024)
            if item.get('commit_sha256')==parent and p.clock(item['created_at'])<=asof:matches.append(sha)
        # Actual reads, including future discovery, remain bounded by `used`.
        # Only objects contributing to this as-of view enter catalog identity.
        visible_bytes=sum(sizes[('commits',sha)] for sha in visible_commits)+sizes[('catalogs',last['catalog'])]
        visible_bytes+=sum(sizes[('executions',sha)] for sha in matches)
        result.update(status='METADATA_ONLY',commit_sha256=parent,catalog_sha256=last['catalog'],generation=generation,
            matching_execution_metadata=matches,datasets=[dict(dataset=key,status=value.get('status','UNKNOWN'),
                source_namespace=key.split('/')[0]) for key,value in sorted(catalog['datasets'].items())],
            blockers=['ORIGINAL_PACKS_AND_MATCHING_EXECUTION_READER_VERIFICATION_REQUIRED',
                'FRED_ALFRED_RIGHTS_REQUIRED_BEFORE_ANALYSIS_OR_TRAINING'],metadata_bytes=visible_bytes)
    except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
        result.update(status='METADATA_BLOCKED',blockers=['LATEST_LAKE_METADATA_UNAVAILABLE_INVALID_OR_OVER_BUDGET'])
    return result


def restore_reference(transport,execution_sha,root,*,cutoff):
    """Restore only immutable receipt/native references; primary bytes stay in their archive."""
    pin(execution_sha);root=Path(root)
    p.check(not root.exists() and not any(q.is_symlink() for q in (root,*root.parents)),'DATA_CENTER_REFERENCE_EXISTS_OR_SYMLINK')
    raw=p.read_object(transport,p.PREFIX+'/executions/'+execution_sha+'.json',execution_sha,128*1024)
    value=p.f.strict_json(raw);p.check(type(value) is dict and value.get('schema')=='a4-primary-collection-execution-v1',
        'DATA_CENTER_REFERENCE_SCHEMA')
    exclusive(root/'execution.json',raw)
    if p.clock(value['completed_at'])>p.clock(cutoff):return dict(root=str(root),execution_sha256=execution_sha)
    publications=value.get('analysis_publication',[])
    p.check(type(publications) is list and len(publications)<=2 and all(type(r) is dict for r in publications),
        'DATA_CENTER_REFERENCE_PUBLICATION')
    refs=[r for r in publications if r.get('kind')=='request']
    if refs:
        p.check(len(refs)==1,'DATA_CENTER_REFERENCE_REQUEST');ref=refs[0];pin(ref['sha256'])
        p.check(ref['path']==p.PREFIX+'/reports/'+ref['sha256']+'.json','DATA_CENTER_REFERENCE_SCOPE')
        raw=p.read_object(transport,ref['path'],ref['sha256'],256*1024)
        request=market.verify_request(raw,ref['sha256'],value['cutoff'],market.current_session(value['cutoff']))
        exclusive(root/'inputs/request.json',raw)
        try:
            market.verify_request(raw,ref['sha256'],cutoff,market.current_session(cutoff))
            for spec in request['inputs']:
                if not collector.retained_source_input(spec):continue
                body=p.read_object(transport,p.PREFIX+'/objects/'+pin(spec['sha256']),spec['sha256'],market.input_limit(spec))
                dest=root/'inputs'/market.safe_path(spec['path']);exclusive(dest,body)
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            exclusive(root/'native_restore_blocked.json',encoded(dict(status='BLOCKED',reason='NATIVE_ORIGINALS_NOT_CURRENT_OR_NOT_ARCHIVED')))
    return dict(root=str(root),execution_sha256=execution_sha)


def render_catalog(catalog):
    lines=['# A4 unified research data center','',f"As of: {catalog['cutoff']}",
        f"Current diagnosis: {catalog['current_diagnosis']['status']}",
        f"Historical evaluation: {catalog['historical_evaluation']['status']} (not executed)",
        f"Future view: {catalog['future_view']['status']} (no calibrated forecast)",'',
        'Originals remain in the existing archives. Source, PIT, training and portfolio admission remain separate.','',
        '| Feed | Source state | Series | Native observations | Observation range | Latest source availability |',
        '| --- | --- | ---: | ---: | --- | --- |']
    for feed,item in catalog['selected_sources'].items():
        series=item['series'];first=min((r['first_observation'] for r in series),default='UNKNOWN')
        last=max((r['last_observation'] for r in series),default='UNKNOWN')
        lines.append(f"| {feed} | {item['status']} | {len(series)} | {item.get('observations',0)} | {first} .. {last} | {item.get('collected_at','UNKNOWN')} |")
    lines+=['','Native weekly/monthly/quarterly observations are not multiplied into independent daily samples.',
        'Current revised histories do not certify what was known at an earlier investment decision.','',
        'Legacy Lake: '+catalog['legacy_lake']['status']+'; original packs/execution require their existing Reader.',
        'Price/financial route: '+catalog['price_and_financial_route']['status'],
        'Missing learning targets: '+', '.join(catalog['learning']['missing_targets']),
        'SPY/QQQ input readiness: '+catalog['learning']['benchmark_research_status']+' (not a fit or completed backtest)',
        'Missing benchmark targets: '+', '.join(catalog['learning']['missing_benchmark_targets']),
        'Learning blockers: '+', '.join(catalog['learning']['blockers']),
        'Rights-blocked sources: '+', '.join(catalog['rights_blocked_sources']),'']
    lines+=['## Past balance-change descriptions','',
        'Current revised histories only; no test of what an investor knew then, causality, forecasts or stock/MMF transfers.','',
        '| Pair | Exact weekly changes | Range | Descriptive correlation |', '| --- | ---: | --- | ---: |']
    for item in catalog['retrospective_descriptions']:
        value='INSUFFICIENT_EVIDENCE' if item['pearson_correlation'] is None else f"{item['pearson_correlation']:.4f}"
        lines.append(f"| {item['left']} / {item['right']} | {item['paired_changes']} | {item['first_change']} .. {item['last_change']} | {value} |")
    for item in catalog.get('dated_vintage_sources',[]):
        row=item['latest']
        lines+=['',f"RTDSM {item['feed']}: {item['vintages']} retained vintages; {row['vintage_label']}, "
            f"observation {row['observation_date']}, value {row['value']} {row['unit']}; "
            f"research availability bound {row['available_at']} ({row['availability_basis']}).",
            'Monthly observations and quarterly vintage releases remain distinct. Exact publication time and training admission are unverified.']
    for item in catalog.get('dated_extension_sources',[]):
        lines+=['',f"RTDSM extension {item['feed']}: {item['vintages']} retained vintages; research bytes only.",
            'Source/PIT/learning/current-risk admission remains false. Related G17/CPI components are not independent votes.']
    if 'long_horizon_preparation' in catalog:
        capacity=catalog['long_horizon_preparation']
        lines+=['',f"504-session preparation: dense maximum at the current input ceiling is "
            f"{capacity['dense_mature_nonoverlap_window_upper_bound']} mature windows before OOS training; "
            f"{capacity['required_nonoverlap_windows']} are required. This is arithmetic, not a backtest or an extended forecast release."]
    context=catalog.get('flow_relationships',{})
    lines+=['', 'Flow/benchmark research: '+context.get('status','NOT_CONFIGURED'),
        'Private current-vintage descriptive relationships only; zero fits, no causal or predictive admission.']
    if context.get('status')=='CURRENT_VINTAGE_DESCRIPTIVE_ONLY':
        available=sum(r['pearson'] is not None for r in context['results'])
        lines.append(f"Price target session: {context['price_target_session']}; available pairs: {available}/{len(context['results'])}.")
    if 'index_direction' in catalog:
        direction=catalog['index_direction']
        lines+=['', '## Observed index direction', '', f"Status: {direction['status']}"]
        if 'series' in direction:
            lines.append(f"Latest completed XNYS session: {direction['expected_session']}. "
                         f"Latest common session: {direction['common_session'] or 'unavailable'}.")
            for series, item in direction['series'].items():
                lines.append(f"- {series}: {item['status']}, latest close {item['latest_session'] or 'unavailable'}.")
            for item in direction['horizons']:
                if item['status']=='OBSERVED':
                    changes=', '.join(f"{name} {value:+.2%}" for name,value in item['price_returns'].items())
                    lines.append(f"- {item['sessions']} sessions: {item['direction']} ({changes}).")
            lines+=['', 'Price-index closes via FRED. Changes are realized, and the index pair is separate from native risk.']
    return '\n'.join(lines)


def build(captures,*,cutoff,output_dir,transport=None,source_transport=None,probe_lake=False,learning_root=None,
          learning_policy_sha256=None,code_sha=None,vintage_references=None,extension_vintage_references=None,
          flow_price_root=None,flow_policy_root=None,flow_policy_sha256=None,
          index_captures=None,index_policy_root=None,index_policy_sha256=None):
    """Produce a hash-bound as-of view; old successes never hide newer failed attempts."""
    now=p.clock(cutoff);cutoff=now.isoformat()
    flow_rows=[];flow_objects=[];flow_context=dict(status='NOT_CONFIGURED',model_fits=0)
    identity=index_identity();p.check(identity[Path(__file__).name]==LOADED_INDEX_SHA256,'DATA_CENTER_LOADED_CODE_CHANGED')
    if index_policy_sha256 is not None:
        p.check(identity.get(Path(index_direction.__file__).name)==LOADED_INDEX_DIRECTION_SHA256,
            'DATA_CENTER_INDEX_DIRECTION_CODE_CHANGED')
    p.check((code_sha is None and transport is None) or type(code_sha) is str and re.fullmatch('[a-f0-9]{40}',code_sha),
        'DATA_CENTER_PUBLICATION_CODE_PIN')
    p.check(type(captures) is list and 0<len(captures)<=MAX_CAPTURES and
        all(type(s) is dict and set(s)=={'root','execution_sha256'} for s in captures),'DATA_CENTER_CAPTURE_BUDGET')
    vintage_references=[] if vintage_references is None else vintage_references
    extension_vintage_references=[] if extension_vintage_references is None else extension_vintage_references
    p.check(type(vintage_references) is list and type(extension_vintage_references) is list and
        len(vintage_references)+len(extension_vintage_references)<=MAX_CAPTURES,'DATA_CENTER_COMBINED_VINTAGE_BUDGET')
    root=Path(output_dir);p.check(not root.exists() and not any(q.is_symlink() for q in (root,*root.parents)),
        'DATA_CENTER_OUTPUT_EXISTS_OR_SYMLINK')
    originals=[Path(item['root']) for item in captures]
    p.check(all(not any(q.is_symlink() for q in (r,*r.parents)) for r in originals),'DATA_CENTER_SOURCE_SYMLINK')
    roots=[r.resolve(strict=True) for r in originals]
    p.check(all(not (r.is_relative_to(root.resolve()) or root.resolve().is_relative_to(r)) for r in roots),
        'DATA_CENTER_OUTPUT_OVERLAP')
    if learning_root is not None:
        lr=Path(learning_root).resolve();p.check(not(lr.is_relative_to(root.resolve()) or root.resolve().is_relative_to(lr)),
            'DATA_CENTER_LEARNING_OVERLAP')
    root.mkdir(parents=True);audit=[];attempts=[];sources=[];prepared={};seen=set();rows_used=0
    source_transport=source_transport or transport
    budget={'bytes':0};remote=OriginalReader(source_transport,budget=budget) if source_transport is not None else None
    for spec,source in zip(captures,roots):
        sha=pin(spec['execution_sha256']);p.check(sha not in seen,'DATA_CENTER_DUPLICATE_EXECUTION');seen.add(sha)
        p.check(not (source/'execution.json').is_symlink(),'DATA_CENTER_EXECUTION_SYMLINK')
        raw=market.bounded(source/'execution.json',128*1024)
        p.check(digest(raw)==sha,'DATA_CENTER_EXECUTION_HASH');execution=p.f.strict_json(raw)
        p.check(type(execution) is dict and execution.get('schema')=='a4-primary-collection-execution-v1'
            and type(execution.get('code_sha')) is str and re.fullmatch('[a-f0-9]{40}',execution['code_sha']),
            'DATA_CENTER_EXECUTION_SCHEMA')
        p.check(execution.get('status') in {'BLOCKED_SOURCE_CAPTURE','PARTIAL_RESEARCH_CAPTURE',
            'LOCAL_RESEARCH_CAPTURE_COMPLETE','DURABLE_PARTIAL_RESEARCH_CAPTURE','LOCAL_PARTIAL_RESEARCH_CAPTURE',
            'DURABLE_RESEARCH_CAPTURE_COMPLETE','LOCAL_TRANSPORT_CHECKED','BLOCKED_DURABLE_PUBLICATION'},
            'DATA_CENTER_EXECUTION_STATUS')
        completed=p.clock(execution['completed_at'])
        p.check(p.clock(execution['cutoff'])<=completed,'DATA_CENTER_EXECUTION_CLOCK')
        if completed>now:
            audit.append(dict(execution_sha256=sha,status='EXCLUDED_FUTURE_ATTEMPT'));continue
        generations=execution.get('generation_sha256s')
        p.check(type(generations) is list and all(type(s) is str for s in generations)
            and len(generations)==len(set(generations)) and len(generations)<=len(FEEDS)
            and type(execution.get('originals')) is int and execution['originals']==len(generations),
            'DATA_CENTER_GENERATION_BUDGET')
        for gen in generations:pin(gen)
        legacy='requested_feeds' not in execution
        if legacy:
            p.check(execution['originals']<=len(collector.FEED_ORDER) and execution.get('economic_inputs_enabled',False) is False
                and execution.get('financing_inputs_enabled',False) is False,'DATA_CENTER_LEGACY_CORE_PROFILE')
        requested=list(collector.FEED_ORDER) if legacy else execution['requested_feeds']
        p.check(type(requested) is list and all(type(s) is str for s in requested) and len(requested)==len(set(requested))
            and set(collector.FEED_ORDER)<=set(requested)<=set(FEEDS),
            'DATA_CENTER_REQUESTED_FEEDS')
        failures=execution.get('failures')
        p.check(type(failures) is list and len(failures)<=32 and all(type(r) is dict and
            set(r)<={'feed','blocker','http_status'} and r.get('feed') in (*FEEDS,'archive','analysis') and
            type(r.get('blocker')) is str and re.fullmatch('[A-Z0-9_]{1,100}',r['blocker']) and
            ('http_status' not in r or type(r['http_status']) is int and 100<=r['http_status']<=599) for r in failures),
            'DATA_CENTER_FAILURE_SCHEMA')
        attempt=dict(execution_sha256=sha,cutoff=execution['cutoff'],completed_at=execution['completed_at'],producer_code_sha=execution['code_sha'],
            declared_status=execution['status'],requested_feeds=requested,failures=execution['failures'],
            legacy_core_profile_inferred=legacy,generation_sha256s=generations)
        refs=execution.get('analysis_publication',[])
        p.check(type(refs) is list and len(refs) in {0,2},'DATA_CENTER_ANALYSIS_REFERENCES')
        kinds=set()
        for ref in refs:
            p.check(type(ref) is dict and set(ref)=={'kind','path','sha256','bytes'} and ref['kind'] in {'request','report'}
                and ref['kind'] not in kinds,'DATA_CENTER_ANALYSIS_REFERENCES')
            pin(ref['sha256']);p.check(ref['path']==p.PREFIX+'/reports/'+ref['sha256']+'.json'
                and type(ref['bytes']) is int and 0<ref['bytes']<=market.MAX_FILE_BYTES,'DATA_CENTER_ANALYSIS_SCOPE')
            kinds.add(ref['kind'])
        attempt['analysis_request_sha256']=next((r['sha256'] for r in refs if r['kind']=='request'),None)
        attempts.append(attempt)
        reader=remote or OriginalReader(LocalTransport(source/'archive'),local=True,budget=budget)
        durable=True
        if remote is not None:
            try:p.check(p.read_object(remote,p.PREFIX+'/executions/'+sha+'.json',sha,128*1024)==raw,'DATA_CENTER_REMOTE_EXECUTION')
            except (ValueError,OSError):durable=False
        feeds_seen=set()
        skipped=execution['status'].startswith('BLOCKED') or not durable or (source/'publication_failed.json').exists()
        for gen in ([] if skipped else generations):
            meta_raw=p.read_object(reader,p.PREFIX+'/generations/'+pin(gen)+'.json',gen,65536)
            meta=p.f.strict_json(meta_raw);p.check(type(meta) is dict,'DATA_CENTER_GENERATION_SCHEMA');feed=meta['feed']
            p.check(feed in requested and feed not in feeds_seen,'DATA_CENTER_GENERATION_FEED');feeds_seen.add(feed)
            p.check(p.clock(meta['collected_at'])<=p.clock(execution['cutoff']),'DATA_CENTER_CAPTURE_AVAILABILITY')
            pin(meta['original_sha256']);pin(meta['normalized_sha256'])
            item=dict(feed=feed,generation_sha256=gen,execution_sha256=sha,completed_at=execution['completed_at'],
                attempt_cutoff=execution['cutoff'],collected_at=meta['collected_at'],original_sha256=meta['original_sha256'],
                normalized_sha256=meta['normalized_sha256'],status='ARCHIVED_METADATA_ONLY',series=[],**SAFETY)
            prepared[(sha,gen)]=(reader,meta)
            if not durable or (source/'publication_failed.json').exists():
                item.update(status='BLOCKED',blocker='DURABLE_EXECUTION_NOT_VERIFIED')
            sources.append(item)
        failed={r['feed'] for r in execution['failures']}
        for feed in requested:
            if feed not in feeds_seen or feed in failed or execution['status'].startswith('BLOCKED'):
                sources.append(dict(feed=feed,execution_sha256=sha,attempt_cutoff=execution['cutoff'],completed_at=execution['completed_at'],status='BLOCKED',
                    blocker='LATEST_CAPTURE_OR_PUBLICATION_FAILED',series=[],**SAFETY))
    selected={}
    for item in sorted(sources,key=lambda r:(p.clock(r['attempt_cutoff']),r['execution_sha256'],r['status']=='BLOCKED')):
        old=selected.get(item['feed'])
        p.check(old is None or p.clock(old['attempt_cutoff'])!=p.clock(item['attempt_cutoff']) or old['execution_sha256']==item['execution_sha256'],
            'DATA_CENTER_AMBIGUOUS_LATEST_ATTEMPT')
        selected[item['feed']]=item
    # Verify selected originals only. Earlier vintages stay discoverable, never
    # counted again as independent samples or substituted after a latest failure.
    for feed,item in selected.items():
        if item['status']=='BLOCKED':continue
        try:
            reader,meta=prepared[(item['execution_sha256'],item['generation_sha256'])]
            adapter=ADAPTERS[meta['schema']]
            p.check(feed in adapter.FEEDS,'DATA_CENTER_ADAPTER_FEED')
            records,checked=adapter.read_generation(reader,item['generation_sha256'],cutoff=cutoff)
            rows_used+=len(records);p.check(rows_used<=MAX_ROWS,'DATA_CENTER_ROW_BUDGET')
            item.update(status='VERIFIED_BYTES_ONLY',observations=len(records),original_bytes=checked['original_bytes'],
                original_pair_remote_verified=remote is not None and source_transport.remote_verified is True,
                series=summarise(records,feed,cutoff))
            item['retrospective_descriptions']=describe_weekly_history(records,feed,cutoff)
            if flow_policy_sha256 is not None and feed in p.FEEDS:flow_rows.extend(records)
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            item.update(status='BLOCKED',blocker='ORIGINAL_NORMALIZATION_CLOCK_OR_BUDGET_NOT_VERIFIED')
    inputs=root/'inputs';entries=[]
    for feed in FEEDS:
        item=selected.get(feed)
        if item is None or item['status']!='VERIFIED_BYTES_ONLY':continue
        reader,meta=prepared[(item['execution_sha256'],item['generation_sha256'])]
        body=p.read_object(reader,p.PREFIX+'/objects/'+meta['original_sha256'],meta['original_sha256'],p.MAX_ORIGINAL)
        name='originals/'+meta['original_sha256']
        if not (inputs/name).exists():exclusive(inputs/name,body)
        entry=dict(kind='financing_primary' if feed in f.FEEDS else 'macro_primary',feed=feed,path=name,
            sha256=meta['original_sha256'],status='COLLECTED',collected_at=meta['collected_at'],
            observation_start=meta.get('requested_start',meta['first_observation']),observation_through=meta['requested_through'])
        if feed in e.FEEDS:entry['source_request_year']=meta['request_year']
        if feed in f.FEEDS:entry['source_period']=meta['period']
        entries.append(entry)
    # Only the newest attempt may contribute a current native request, never an older fallback.
    native_state=dict(status='NO_EXECUTION_PINNED_NATIVE_REQUEST',operands=0,credit_originals=0)
    if attempts:
        newest=max(attempts,key=lambda r:p.clock(r['cutoff']))
        source=roots[next(i for i,s in enumerate(captures) if s['execution_sha256']==newest['execution_sha256'])]
        try:
            p.check(newest['analysis_request_sha256'] is not None,'DATA_CENTER_NATIVE_EXTERNAL_BINDING')
            p.check(not any(q.is_symlink() for q in (source/'inputs/request.json',source/'inputs')),'DATA_CENTER_NATIVE_SYMLINK')
            raw=market.bounded(source/'inputs/request.json',256*1024)
            request=market.verify_request(raw,newest['analysis_request_sha256'],cutoff,market.current_session(cutoff))
            for spec in request['inputs']:
                if not collector.retained_source_input(spec):continue
                path=source/'inputs'/market.safe_path(spec['path']);body=market.bounded(path,market.input_limit(spec))
                p.check(digest(body)==spec['sha256'] and not any(q.is_symlink() for q in (path,*path.parents)),
                    'DATA_CENTER_NATIVE_ORIGINAL')
                name='native/'+spec['sha256'];exclusive(inputs/name,body);entries.append(dict(spec,path=name))
            count=sum(s['kind'] in collector.NATIVE_KINDS for s in entries)
            credit=sum(collector.retained_source_input(s) and s['kind'] not in collector.NATIVE_KINDS for s in entries)
            native_state=dict(status='ORIGINAL_HASHES_VERIFIED' if count else 'NO_NATIVE_OPERANDS_IN_PINNED_REQUEST',
                operands=count,credit_originals=credit)
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            entries=[s for s in entries if not collector.retained_source_input(s)]
            native_state=dict(status='BLOCKED',operands=0,credit_originals=0,
                blocker='NATIVE_REQUEST_BINDING_CLOCK_OR_ORIGINAL_NOT_VERIFIED')
    request=dict(schema=market.REQUEST_SCHEMA_V2,market='US',session=market.current_session(cutoff),available_at=cutoff,
        expires_at=market.current_request_expiry(entries,cutoff),inputs=entries)
    raw=encoded(request);exclusive(inputs/'request.json',raw);exclusive(inputs/'request.sha256',digest(raw).encode('ascii'))
    core=all(selected.get(feed,{}).get('status')=='VERIFIED_BYTES_ONLY' for feed in collector.FEED_ORDER)
    report=market.load_report(inputs/'request.json',inputs,digest(raw),cutoff=cutoff) if core else market.blocked(
        'DATA_CENTER_LATEST_CORE_INPUT_FAILED_OR_MISSING',cutoff=cutoff,session=request['session'])
    learn=learning_readiness(learning_root,learning_policy_sha256,cutoff)
    dated,vintage_audit,vintage_rows=vintage_context([] if vintage_references is None else vintage_references,cutoff,remote=remote,budget=budget)
    extra,extra_audit,extra_rows=extension_vintage_context(extension_vintage_references or [],cutoff,remote=remote,budget=budget)
    p.check(rows_used+vintage_rows+extra_rows<=MAX_ROWS,'DATA_CENTER_ROW_BUDGET');audit.extend(vintage_audit);audit.extend(extra_audit)
    legacy=lake_metadata(source_transport if probe_lake else None,cutoff)
    p.check(identity==index_identity(),'DATA_CENTER_IMPLEMENTATION_CHANGED')
    catalog=dict(schema=SCHEMA,cutoff=cutoff,mode='RESEARCH_ONLY',status='PARTIAL_RESEARCH',
        implementation=identity,catalog_implementation_sha256=identity[Path(__file__).name],
        access_routes_sha256=identity['research_data_access.json'],
        attempts=sorted(attempts,key=lambda r:(p.clock(r['completed_at']),r['execution_sha256'])),
        sources=sorted(sources,key=lambda r:(r['feed'],r['completed_at'],r['execution_sha256'],r['status'])),
        selected_sources={key:selected[key] for key in sorted(selected)},native_frequencies_preserved=True,
        retrospective_descriptions=[dict(item,generation_sha256=s['generation_sha256'],original_sha256=s['original_sha256'])
            for _,s in sorted(selected.items()) for item in s.get('retrospective_descriptions',[])],
        native_input_state=native_state,dated_vintage_sources=dated,dated_extension_sources=extra,
        long_horizon_preparation=learning.prospective_horizon_capacity(10000,504),
        legacy_lake=legacy,price_and_financial_route=dict(status='LOCATOR_ONLY_NOT_COVERAGE',
            reader='tools/research_model_inputs.py:replay_model_inputs',source_originals_reverified_here=False),
        learning=learn,current_diagnosis=dict(status=report['status'],report_sha256=digest(encoded(report)),
            report_mode='VALIDATED_A4_REPLAY' if report.get('schema')=='market-analysis-report-v2' else 'BLOCKED_LOCAL_DIAGNOSTIC_ONLY',
            enhanced_readiness=report.get('enhanced_readiness',{}),blockers=report.get('market_assessment',{}).get('blockers',[])),
        historical_evaluation=dict(status='INPUTS_VERIFIED_EXECUTION_REQUIRED' if learn['status']=='VALIDATED_RESEARCH_INPUTS_NOT_EXECUTED'
            else 'BLOCKED',executed=False,horizons=list(learning.analysis.HORIZONS),outcomes=list(learning.OUTCOMES),
            benchmark_input_status=learn['benchmark_research_status'],
            blockers=learn['blockers'],current_revised_histories_are_historical_pit=False),
        future_view=dict(status='SCENARIO_CONTEXT_ONLY',forecasts_calibrated=False,
            horizons=report.get('horizon_outlook',[]),conditions=report.get('financing_conditions',{}).get('conditional_scenarios',{}),
            required='Externally reviewed fixed trial and original inputs; existing forecast_release gate'),
        rights_blocked_sources=['ICI_ETF_MMF','ICE_CCC_HY','FINRA_MARGIN_DEBT'],
        request_sha256=digest(raw),provider_requests_executed=0,**SAFETY)
    if flow_policy_sha256 is not None:
        try:
            price_root=Path(flow_price_root);policy_root=Path(flow_policy_root)
            p.check(not any(path.is_symlink() for root in (price_root,policy_root) for path in (root,*root.parents)),'FLOW_INPUT_SYMLINK')
            p.check(not any(path.is_symlink() for path in (policy_root/'flow-research-policy.json',price_root/'execution.json',price_root/'price-view.json',price_root/'dataframe-snapshot.json',price_root/'durable-completion.json')),'FLOW_LEAF_SYMLINK')
            p.check(not any((price_root/name).exists() or (price_root/name).is_symlink()
                for name in ('failure.json','failure-publication-blocked.json')),'FLOW_FAILED_ATTEMPT')
            policy_raw=market.bounded(policy_root/'flow-research-policy.json',65536)
            flow_policy=flow_prices.validate_policy(policy_raw,pin(flow_policy_sha256),cutoff)
            execution_raw=market.bounded(price_root/'execution.json',128*1024);execution=p.f.strict_json(execution_raw)
            p.check(execution.get('schema')=='a4-flow-test-price-execution-v1' and execution.get('status') in
                ('REUSED_SAME_COMPLETED_SESSION','LOCAL_UNQUALIFIED_PRICE_VIEW','DURABLE_UNQUALIFIED_PRICE_VIEW'),'FLOW_PRICE_EXECUTION')
            p.check(execution.get('policy_sha256')==flow_policy_sha256,'FLOW_EXECUTION_POLICY')
            durable_raw=None
            if execution['status']=='DURABLE_UNQUALIFIED_PRICE_VIEW' or transport is not None and transport.remote_verified is True:
                p.check(source_transport is not None and source_transport.remote_verified is True,'FLOW_DURABLE_TRANSPORT_REQUIRED')
                durable_raw=market.bounded(price_root/'durable-completion.json',65536);completion=p.f.strict_json(durable_raw)
                p.check(completion.get('schema')=='a4-flow-price-durable-completion-v1'
                    and completion.get('remote_readback_verified') is True and completion.get('execution_sha256')==digest(execution_raw)
                    and completion.get('policy_sha256')==flow_policy_sha256
                    and completion.get('view_sha256')==execution['view_sha256']
                    and completion.get('snapshot_sha256')==execution['snapshot_sha256']
                    and p.clock(completion['completed_at'])<=now,'FLOW_DURABLE_COMPLETION')
                p.check(p.read_object(source_transport,p.PREFIX+'/reports/'+digest(execution_raw)+'.json',digest(execution_raw),128*1024)==execution_raw,
                    'FLOW_DURABLE_EXECUTION_READBACK')
            view_raw=market.bounded(price_root/'price-view.json',flow_prices.MAX_VIEW_BYTES)
            p.check(digest(view_raw)==execution['view_sha256'],'FLOW_VIEW_PIN');view=p.f.strict_json(view_raw)
            prices=flow_prices.price_series(view,policy_sha256=flow_policy_sha256,cutoff=cutoff,expected_session=market.current_session(cutoff))
            if (price_root/'dataframe-snapshot.json').is_file():snapshot_raw=market.bounded(price_root/'dataframe-snapshot.json',flow_prices.MAX_SNAPSHOT_BYTES)
            else:
                p.check(source_transport is not None,'FLOW_SNAPSHOT_MISSING')
                snapshot_raw=p.read_object(source_transport,p.PREFIX+'/objects/'+view['snapshot_sha256'],view['snapshot_sha256'],flow_prices.MAX_SNAPSHOT_BYTES)
            flow_prices.verify_policy_view(flow_policy,view)
            flow_prices.verify_snapshot(view,snapshot_raw)
            p.check(all(selected.get(feed,{}).get('status')=='VERIFIED_BYTES_ONLY' for feed in p.FEEDS),'FLOW_SELECTED_SOURCE_MISSING')
            flow_context=flow.describe(flow_rows,prices,cutoff=cutoff)
            flow_context.update(price_view_sha256=digest(view_raw),price_snapshot_sha256=view['snapshot_sha256'],
                price_execution_sha256=digest(execution_raw),price_target_session=view['target_session'],
                price_durable_completion_sha256=digest(durable_raw) if durable_raw is not None else None,
                last_paired_source_measurement_date=max(flow_context['results'],key=lambda r:r['last'] or '')['last'],
                price_source_quality='UNQUALIFIED_DATAFRAME_SNAPSHOT',raw_http_originals_available=view['raw_http_originals_available'],
                price_selected_provider=view.get('selected_provider','yfinance'),
                price_provider_attempts=view.get('provider_attempts',[]))
            flow_objects=[policy_raw,snapshot_raw,view_raw,execution_raw]+([durable_raw] if durable_raw is not None else [])
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            flow_context=dict(status='BLOCKED',blocker='FLOW_PRICE_POLICY_SOURCE_OR_REPLAY_REQUIRED',model_fits=0)
    catalog['flow_relationships']=flow_context
    index_objects=[]
    if index_policy_sha256 is not None:
        try:
            index_policy=index_direction.read_policy(index_policy_root,index_policy_sha256,cutoff)
            captures=index_captures if index_captures is not None else dict.fromkeys(index_direction.SERIES)
            observed=index_direction.describe(captures,cutoff=cutoff)
            observed['access_policy_sha256']=index_policy_sha256
            index_objects=[index_policy]+[value[0] for value in captures.values() if value is not None]
            p.check(budget['bytes']+sum(map(len,index_objects))<=MAX_BYTES,'DATA_CENTER_INDEX_READ_BUDGET')
            catalog['index_direction']=observed
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            index_objects=[]
            catalog['index_direction']=dict(status='BLOCKED',blocker='INDEX_POLICY_OR_CSV_NOT_VERIFIED')
    encoded_catalog=encoded(catalog);p.check(len(encoded_catalog)<=4*1024**2,'DATA_CENTER_CATALOG_SIZE');catalog_sha=digest(encoded_catalog)
    exclusive(root/'catalog.json',encoded_catalog);exclusive(root/'market_analysis.json',encoded(report))
    exclusive(root/'catalog.md',render_catalog(catalog).encode('utf-8'))
    exclusive(root/'market_analysis.md',market.render_report(report).encode('utf-8'))
    exclusive(root/'audit.json',encoded(dict(schema='a4-data-center-audit-v1',excluded_attempts=audit,provider_requests_executed=0)))

    def index_boundary():
        checked_at=p.now()
        if index_objects:
            index_direction.read_policy(index_policy_root,index_policy_sha256,checked_at)
            p.check(p.clock(checked_at)>=now and market.current_session(checked_at)==observed['expected_session'],
                'DATA_CENTER_INDEX_SESSION_OR_CLOCK_CHANGED')
        return checked_at

    supplier_end = market.native_supplier_expiry(request['inputs'])

    def supplier_boundary():
        if supplier_end is not None:
            p.check(p.clock(p.now()) < supplier_end, 'DATA_CENTER_SUPPLIER_AUTHORIZATION_EXPIRED')

    def write_verified(name,body,limit,error):
        if index_objects:index_boundary()
        supplier_boundary()
        transport.write(name,body)
        if index_objects:index_boundary()
        p.check(p.read_object(transport,name,digest(body),limit)==body,error)
        supplier_boundary()
        return index_boundary() if index_objects else None

    publication=[]
    if transport is not None:
        try:
            if report.get('schema')=='market-analysis-report-v2':
                # Native operands and supplied credit originals were not primary
                # capture generations. Retain exact bytes once for later replay.
                for spec in request['inputs']:
                    if not collector.retained_source_input(spec):continue
                    body=market.bounded(inputs/market.safe_path(spec['path']),market.input_limit(spec))
                    name=p.PREFIX+'/objects/'+spec['sha256']
                    supplier_boundary()
                    transport.write(name,body)
                    p.check(p.read_object(transport,name,spec['sha256'],market.input_limit(spec))==body,'DATA_CENTER_NATIVE_READBACK')
                publication=collector.publish_analysis(transport,raw,encoded(report),cutoff=cutoff)
            for body in flow_objects:transport.write(p.PREFIX+'/objects/'+digest(body),body)
            for body in index_objects:
                write_verified(p.PREFIX+'/objects/'+digest(body),body,index_direction.MAX_CSV,'DATA_CENTER_INDEX_READBACK')
            write_verified(p.PREFIX+'/catalogs/'+catalog_sha+'.json',encoded_catalog,4*1024**2,'DATA_CENTER_CATALOG_READBACK')
            completed_at=index_boundary()
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            exclusive(root/'publication_failed.json',encoded(dict(stage='CATALOG_OR_REPORT',status='BLOCKED')))
            raise ValueError('DATA_CENTER_PUBLICATION_FAILED') from None
    receipt=dict(schema='a4-data-center-execution-v1',catalog_sha256=catalog_sha,cutoff=cutoff,
        repository='wscha231/r1000-quant-engine',producer_code_sha=code_sha,
        selected_core_verified=core,
        status='DURABLE_RESEARCH_INDEX_COMPLETE' if transport is not None and transport.remote_verified is True else 'LOCAL_RESEARCH_INDEX_COMPLETE',
        source_executions=[r['execution_sha256'] for r in catalog['attempts']],analysis_publication=publication,
        completed_at=completed_at if transport is not None else p.now(),provider_requests_executed=0,model_fit_performed=False,**SAFETY)
    if transport is not None and index_objects:
        receipt['index_direction_verification_required']=True
    body=encoded(receipt)
    if not receipt.get('index_direction_verification_required') and (transport is None or supplier_end is None):
        exclusive(root/'execution.json',body)
    if transport is not None:
        try:
            execution_sha=digest(body)
            verified_at=write_verified(p.PREFIX+'/index-executions/'+execution_sha+'.json',body,128*1024,
                'DATA_CENTER_EXECUTION_READBACK')
            if verified_at is not None:
                # A clock rollover during receipt copy/readback must leave the candidate unverified in Drive.
                proof=encoded(dict(schema=index_direction.VERIFICATION,execution_sha256=execution_sha,
                    session=observed['expected_session'],verified_at=verified_at))
                write_verified(p.PREFIX+'/index-verifications/'+execution_sha+'.json',proof,4096,
                    'DATA_CENTER_INDEX_VERIFICATION_READBACK')
                exclusive(root/'execution.json',body)
            elif supplier_end is not None:
                exclusive(root/'execution.json',body)
        except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
            exclusive(root/'publication_failed.json',encoded(dict(stage='EXECUTION_RECEIPT',status='BLOCKED',execution_sha256=digest(body))))
            raise ValueError('DATA_CENTER_EXECUTION_READBACK_FAILED') from None
    return catalog,receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-root',action='append',default=[])
    parser.add_argument('--execution-sha256',action='append',default=[])
    parser.add_argument('--remote-execution-sha256',action='append',default=[])
    parser.add_argument('--cutoff',required=True);parser.add_argument('--output-dir',required=True)
    parser.add_argument('--publish',action='store_true');parser.add_argument('--probe-lake-metadata',action='store_true')
    parser.add_argument('--code-sha',default=os.environ.get('GITHUB_SHA'))
    parser.add_argument('--learning-input-root');parser.add_argument('--learning-policy-sha256')
    parser.add_argument('--flow-price-root');parser.add_argument('--flow-policy-root');parser.add_argument('--flow-policy-sha256')
    parser.add_argument('--vintage-generation-sha256',action='append',default=[])
    parser.add_argument('--vintage-archive-root',help='Existing local archive; omit to read the explicit vintage pins from Drive')
    parser.add_argument('--extension-vintage-generation-sha256',action='append',default=[])
    parser.add_argument('--extension-vintage-archive-root')
    parser.add_argument('--extension-vintage-execution-sha256',action='append',default=[])
    args=parser.parse_args()
    attempt_root=Path(args.output_dir)
    owned=not attempt_root.exists() and not any(q.is_symlink() for q in (attempt_root,*attempt_root.parents))
    try:
        p.check(len(args.capture_root)==len(args.execution_sha256),'DATA_CENTER_CAPTURE_BINDING')
        p.check(len(args.extension_vintage_generation_sha256)==len(args.extension_vintage_execution_sha256),'DATA_CENTER_EXTENSION_EXECUTION_REFERENCES')
        if args.publish:p.check(type(args.code_sha) is str and re.fullmatch('[a-f0-9]{40}',args.code_sha),'DATA_CENTER_PUBLICATION_CODE_PIN')
        reader=RcloneTransport(os.environ['MACRO_RESEARCH_REMOTE']) if args.publish or args.remote_execution_sha256 or (
            args.vintage_generation_sha256 and args.vintage_archive_root is None) or (args.extension_vintage_generation_sha256 and args.extension_vintage_archive_root is None) else None
        specs=[dict(root=r,execution_sha256=s) for r,s in zip(args.capture_root,args.execution_sha256)]
        p.check(len(specs)+len(args.remote_execution_sha256)<=MAX_CAPTURES,'DATA_CENTER_CAPTURE_BUDGET')
        cache=Path(args.output_dir).with_name(Path(args.output_dir).name+'-references')
        for sha in args.remote_execution_sha256:specs.append(restore_reference(reader,sha,cache/pin(sha),cutoff=args.cutoff))
        catalog,receipt=build(specs,
            cutoff=args.cutoff,output_dir=args.output_dir,transport=reader if args.publish else None,source_transport=reader,
            probe_lake=args.probe_lake_metadata,
            learning_root=args.learning_input_root,learning_policy_sha256=args.learning_policy_sha256,code_sha=args.code_sha,
            flow_price_root=args.flow_price_root,flow_policy_root=args.flow_policy_root,flow_policy_sha256=args.flow_policy_sha256,
            vintage_references=[dict(root=args.vintage_archive_root,generation_sha256=s) for s in args.vintage_generation_sha256],
            extension_vintage_references=[dict(root=args.extension_vintage_archive_root,generation_sha256=s,execution_sha256=x) for s,x in zip(args.extension_vintage_generation_sha256,args.extension_vintage_execution_sha256)])
        print(encoded(dict(status=receipt['status'],catalog_sha256=receipt['catalog_sha256'],
            current_diagnosis=catalog['current_diagnosis']['status'],historical_evaluation=catalog['historical_evaluation']['status'],
            future_view=catalog['future_view']['status'])).decode().strip())
        return 0 if receipt['selected_core_verified'] and (args.flow_policy_sha256 is None or
            catalog['flow_relationships']['status']=='CURRENT_VINTAGE_DESCRIPTIVE_ONLY') else 2
    except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):
        if owned and attempt_root.is_dir() and not any(q.is_symlink() for q in (attempt_root,*attempt_root.parents)):
            if not (attempt_root/'failure.json').exists():
                exclusive(attempt_root/'failure.json',encoded(dict(schema='a4-data-center-failure-v1',
                    status='BLOCKED',blocker='DATA_CENTER_INPUT_OR_READBACK_INVALID',completed_at=p.now(),**SAFETY)))
        print('{"status":"BLOCKED","blocker":"DATA_CENTER_INPUT_OR_READBACK_INVALID"}')
        return 2


if __name__=='__main__':raise SystemExit(main())
