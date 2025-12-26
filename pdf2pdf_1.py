import os
import sys
import time
import uuid
import PyPDF2
import argparse
import concurrent.futures
from subprocess import Popen, PIPE

ap = argparse.ArgumentParser()
ap.add_argument("-i", "--input", required=True,
                help="path to the input pdf file")
ap.add_argument("-p", "--pages", required=False,
                help="pages quantity in input pdf file")
ap.add_argument("-o", "--outpath", required=True,
                help="output folder path without ending \\")
ap.add_argument("-n", "--name", required=False, help="pages template name")
ap.add_argument("-r", "--resolution", required=False, type=int,
                help="desired pages resolution in dpi")
args = vars(ap.parse_args())

file_path = args["input"]
image_path = args["outpath"]
pages_name = ''
if args["name"]:
    pages_name = args["name"]
else:
    pages_name = os.path.basename(file_path)
if args["resolution"]:
    resolution = args["resolution"]
else:
    resolution = 300


def platform_check(arg='bin'):
    if arg == 'bin':
        if sys.platform.startswith('linux'):
            value = r'/usr/bin'
        elif sys.platform.startswith('win32'):
            value = r'./bin'
    else:
        if sys.platform.startswith('linux'):
            value = arg
            #cmd = cmd.replace("\'","")
        elif sys.platform.startswith('win32'):
            value = arg+'.exe'

    return value
def cmd_format(cmd):
    if sys.platform.startswith('linux'):
        cmd = cmd.replace('\"','').replace("\'", "")
    return cmd



bin_path = platform_check()
poppler_path = bin_path
libtiff = bin_path
compression = 'g4'


def create_folder(base_path, name):
    out_folder_name = name
    if name == None:
        out_folder_name = uuid.uuid4()
    path = f'{base_path}/{out_folder_name}'
    try:
        os.mkdir(path)
    except OSError:
        print("Creation of the directory %s failed" % path)
    else:
        print("Successfully created the directory %s " % path)

    return path


def pdfinfo_from_path(file_path, poppler_path):
    if args["pages"] == None:
        # max_pages = None
        pdfinfo = platform_check('pdfinfo')
        cmd = [
            '"%s/%s"' % (poppler_path, pdfinfo),
            '"%s"' % file_path
        ]
        cmd = ' '.join(cmd)
        cmd = cmd_format(cmd)
        print('cmd:', cmd)
        process = Popen(cmd, stdout=PIPE, stderr=PIPE, shell=True)
        try:
            outs, err = process.communicate(input=None, timeout=None)
            process.wait()
            try:
                outs_info = outs.decode("utf-8")
                #print('outs:', outs_info)
            except:
                outs_info = outs.decode("cp866")
            #outs_info = unicode(outs, errors='ignore')
            outs_info = outs_info.split('\n')
            #print('outs:', outs_info)
            for i in outs_info:
                info = i.split(':')
                if info[0] == 'Pages':
                    max_pages = info[1].strip()
            return int(max_pages)
        except:
            print("Error, can not communicate with process.")
    else:
        max_pages = args["pages"]
        return max_pages


def image_from_pdf_to_file_by_page(file_path, poppler_path, first_page,
                                   last_page, resolution, gray_path,
                                   bilevel_path):
    page = f'{gray_path}/{pages_name}'#-{first_page}.tif'
    bilevel_file = f'{bilevel_path}/{pages_name}-{first_page}.tif'
    print('page: ', page)
    print('bilevel_file: ', bilevel_file)
    pdftoppm = platform_check('pdftoppm')
    cmd = [
        '"%s/%s"' % (poppler_path, pdftoppm),
        '-r %s' % str(resolution),
        '-f %s' % str(first_page),
        '-l %s' % str(last_page),
        '-aa yes',
        '-aaVector yes',
        '-gray',
        '-tiff',
        '-tiffcompression none',
        '"%s"' % file_path,
        '"'+page+'"'
    ]

    cmd = ' '.join(cmd)
    cmd = cmd_format(cmd)

    #print('cmd :', cmd)
    #with open(page, "wb") as gray_file:
    process = Popen(cmd,
                        stdout=PIPE,
                        stderr=PIPE,
                        shell=True,
                        bufsize=-1)
        # outs, err = process.communicate()
    process.wait()
    tobilevel(f'{page}-{first_page}.tif', bilevel_file)


def image_from_pdf(file_path, poppler_path, resolution, gray_path,
                   bilevel_path):
    max_pages = pdfinfo_from_path(file_path, poppler_path)
    print("max pages:", max_pages)
    with concurrent.futures.ProcessPoolExecutor() as executor:
        for i in range(int(max_pages)):
            print('i =', i)
            executor.submit(image_from_pdf_to_file_by_page, file_path,
                            poppler_path, i + 1 , i + 2, resolution, gray_path,
                            bilevel_path)


def tobilevel(infile, outfile):
    tiffdither = platform_check('tiffdither')
    cmd = [
        '"%s/%s"' % (libtiff, tiffdither),
        '-c %s' % compression,
        '"%s"' % infile,
        '"%s"' % outfile
    ]
    cmd = ' '.join(cmd)
    cmd = cmd_format(cmd)
    process = Popen(cmd, shell=True)
    process.wait()


def topdf(infile, outfile):
    tiff2pdf = platform_check('tiff2pdf')
    cmd = [
        '"%s/%s"' % (libtiff, tiff2pdf),
        '-j ',
        '-q 100',
        '-o "%s"' % outfile,
        '"%s"' % infile,
    ]
    cmd = ' '.join(cmd)
    cmd = cmd_format(cmd)
    process = Popen(cmd, shell=True)
    process.wait()
    # os.remove(infile)


def combine_pdf(pdfs, output):
    # creating pdf file merger object
    pdfmerger = PyPDF2.PdfFileMerger()

    pdfs.sort(key=lambda x: int(os.path.basename(x)
                                .rsplit('-', maxsplit=1)[1]
                                .split('.pdf')[0]))
    # appending pdfs one by one
    for pdf in pdfs:
        pdfmerger.append(pdf)
        print(pdf)
    print("output: " + output)
    # writing combined pdf to output pdf file
    with open(output, 'wb') as f:
        # pass
        pdfmerger.write(f)
    pdfmerger.close()


def process_folder(in_path, out_path, func):
    pages = []
    # print(os.listdir(in_path))
    for fname in os.listdir(in_path):
        # print('for loop')
        file_path = f'{os.path.abspath(in_path)}/{fname}'
        print(f'file_path: {file_path}')

        # print("out_file: "+out_file)
        if func.__name__ == 'topdf':
            # print('first if')
            pdf_name = fname.replace('.tif', '.pdf')
            out_file = f'{out_path}/{pdf_name}'
            func(file_path, out_file)
        if func.__name__ == 'combine_pdf':
            # print('second if')
            pages.append(file_path)

        if func.__name__ == 'combine_pdf':
           #print("file_path:", file_path)
           out_file = f'{os.path.dirname(in_path)}/{os.path.basename(file_path).split(".pdf")[0]}_processed.pdf'
           # print("out_file: " + out_file)
           func(pages, out_file)


def rmdir(path):
    for fname in os.listdir(path):
        os.remove(f'{path}/{fname}')
    os.rmdir(path)


if __name__ == "__main__":
    t0 = time.time()
    print("Start time: ", time.strftime("%H:%M:%S", time.localtime(t0)))

    base_path = create_folder(image_path, None)
    gray_path = create_folder(base_path, "gray")
    bilevel_path = create_folder(base_path, "bilevel")
    pdf_path = create_folder(base_path, "pdf")

    image_from_pdf(file_path, poppler_path,
                   resolution, gray_path, bilevel_path)
    process_folder(bilevel_path, pdf_path, topdf)
    process_folder(pdf_path, os.path.dirname(pdf_path), combine_pdf)

    rmdir(gray_path)
    rmdir(bilevel_path)
    rmdir(pdf_path)

    t1 = time.time() - t0
    print("End time: ", time.strftime("%H:%M:%S", time.localtime(time.time())))
    totaltime = time.strftime("%H:%M:%S", time.gmtime(t1))
    print("Processing time: ", totaltime)
    print(f'Number of processors is {os.cpu_count()}')
